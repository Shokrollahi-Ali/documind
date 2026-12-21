import { getDocumentHistoryConfiguration, isDocumentId } from "@/lib/server/document-api";
import { getSessionHeaders } from "@/lib/server/session-cookies";

export async function GET(
  request: Request,
  { params }: { params: Promise<{ documentId: string }> },
): Promise<Response> {
  const { documentId } = await params;
  if (!isDocumentId(documentId)) {
    return Response.json({ detail: "Invalid document ID." }, { status: 422 });
  }

  const query = new URL(request.url).searchParams;
  const limit = Number(query.get("limit") ?? "50");
  const beforePositionValue = query.get("before_position");
  const beforePosition = beforePositionValue === null ? null : Number(beforePositionValue);
  if (
    !Number.isSafeInteger(limit) || limit < 1 || limit > 100 ||
    (beforePosition !== null && (!Number.isSafeInteger(beforePosition) || beforePosition < 1))
  ) {
    return Response.json({ detail: "Invalid pagination parameters." }, { status: 422 });
  }

  let configuration: ReturnType<typeof getDocumentHistoryConfiguration>;
  let headers: Headers;
  try {
    configuration = getDocumentHistoryConfiguration(documentId);
    headers = getSessionHeaders(request);
  } catch (error) {
    console.error("Invalid document history configuration", error);
    return Response.json({ detail: "Conversation history is not configured." }, { status: 503 });
  }

  configuration.url.searchParams.set("limit", String(limit));
  if (beforePosition !== null) {
    configuration.url.searchParams.set("before_position", String(beforePosition));
  }

  const timeoutSignal = AbortSignal.timeout(configuration.timeoutMs);
  try {
    const response = await fetch(configuration.url, {
      headers,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([request.signal, timeoutSignal]),
    });
    return new Response(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch (error) {
    console.error("Document history request failed", error);
    return Response.json(
      { detail: "Conversation history is temporarily unavailable." },
      { status: timeoutSignal.aborted ? 504 : 502 },
    );
  }
}
