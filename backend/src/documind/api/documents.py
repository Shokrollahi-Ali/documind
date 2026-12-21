from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from documind.api.dependencies import get_current_user, get_settings, limit_uploads
from documind.api.routes import DOCUMENT_ID, DOCUMENTS
from documind.api.upload_validation import validate_document_upload
from documind.core.config import Settings
from documind.db.session import get_database_session
from documind.documents.service import (
    create_document,
    delete_document,
    get_document,
    list_documents,
)
from documind.models.user import User
from documind.schemas.document import DocumentListResponse, DocumentResponse
from documind.storage.s3 import get_s3_client

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
else:
    from botocore.client import BaseClient as S3Client

logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])


@router.post(
    DOCUMENTS,
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_uploads)],
)
async def upload_document(
    file: UploadFile,
    user: Annotated[User, Depends(get_current_user)],
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
    s3_client: Annotated[S3Client, Depends(get_s3_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentResponse:

    try:
        metadata = await validate_document_upload(file, settings)

        try:
            document = await create_document(
                owner_id=user.id,
                database_session=database_session,
                s3_client=s3_client,
                file=file.file,
                metadata=metadata,
                bucket=settings.s3_bucket,
            )
        except (BotoCoreError, ClientError, S3UploadFailedError) as error:
            logger.exception("Document upload failed during storage")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Document storage is temporarily unavailable",
            ) from error
        except SQLAlchemyError as error:
            logger.exception("Document upload failed during database persistence")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Document persistence is temporarily unavailable",
            ) from error
        return DocumentResponse.model_validate(document)

    finally:
        await file.close()


@router.get(DOCUMENT_ID, response_model=DocumentResponse)
async def retrieve_document(
    document_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
) -> DocumentResponse:
    try:
        document = await get_document(
            database_session=database_session,
            document_id=document_id,
            owner_id=user.id,
        )
    except SQLAlchemyError as error:
        logger.exception("Document retrieval failed during database lookup")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document persistence is temporarily unavailable",
        ) from error

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    return DocumentResponse.model_validate(document)


@router.get(DOCUMENTS, response_model=DocumentListResponse)
async def retrieve_documents(
    user: Annotated[User, Depends(get_current_user)],
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentListResponse:
    try:
        documents = await list_documents(
            owner_id=user.id,
            database_session=database_session,
            limit=limit + 1,
            offset=offset,
        )
    except SQLAlchemyError as error:
        logger.exception("Document listing failed during database lookup")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document persistence is temporarily unavailable",
        ) from error

    return DocumentListResponse(
        items=[DocumentResponse.model_validate(document) for document in documents[:limit]],
        has_more=len(documents) > limit,
        limit=limit,
        offset=offset,
    )


@router.delete(DOCUMENT_ID, status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def remove_document(
    document_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
    s3_client: Annotated[S3Client, Depends(get_s3_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    try:
        deleted = await delete_document(
            owner_id=user.id,
            database_session=database_session,
            s3_client=s3_client,
            document_id=document_id,
            bucket=settings.s3_bucket,
        )
    except SQLAlchemyError as error:
        logger.exception("Document deletion failed during database persistence")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document persistence is temporarily unavailable",
        ) from error

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
