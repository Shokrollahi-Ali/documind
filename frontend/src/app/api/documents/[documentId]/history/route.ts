import { getDocumentHistoryConfiguration, isDocumentId } from "@/lib/server/document-api";
import { jsonError } from "@/lib/server/json-request";
import { getSessionHeaders } from "@/lib/server/session-cookies";

const defaultHistoryLimit = 50;
const minimumHistoryLimit = 1;
const maximumHistoryLimit = 100;
const minimumBeforePosition = 1;

type HistoryPagination = {
  limit: number;
  beforePosition: number | null;
};

function isIntegerInRange(value: number, minimum: number, maximum: number = Number.MAX_SAFE_INTEGER): boolean {
  return Number.isSafeInteger(value) && value >= minimum && value <= maximum;
}

function parsePagination(query: URLSearchParams): HistoryPagination | null {
  const limitValue = query.get("limit");
  const limit = limitValue === null ? defaultHistoryLimit : Number(limitValue);
  if (!isIntegerInRange(limit, minimumHistoryLimit, maximumHistoryLimit)) return null;

  const beforePositionValue = query.get("before_position");
  if (beforePositionValue === null) return { limit, beforePosition: null };

  const beforePosition = Number(beforePositionValue);
  if (!isIntegerInRange(beforePosition, minimumBeforePosition)) return null;

  return { limit, beforePosition };
}

export async function GET(
  request: Request,
  { params }: { params: Promise<{ documentId: string }> },
): Promise<Response> {
  const { documentId } = await params;
  if (!isDocumentId(documentId)) return jsonError("Invalid document ID.", 422);

  const pagination = parsePagination(new URL(request.url).searchParams);
  if (pagination === null) return jsonError("Invalid pagination parameters.", 422);

  let configuration: ReturnType<typeof getDocumentHistoryConfiguration>;
  let headers: Headers;
  try {
    configuration = getDocumentHistoryConfiguration(documentId);
    headers = getSessionHeaders(request);
  } catch (error) {
    console.error("Invalid document history configuration", error);
    return jsonError("Conversation history is not configured.", 503);
  }

  configuration.url.searchParams.set("limit", String(pagination.limit));
  if (pagination.beforePosition !== null) {
    configuration.url.searchParams.set("before_position", String(pagination.beforePosition));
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
    return jsonError("Conversation history is temporarily unavailable.", timeoutSignal.aborted ? 504 : 502);
  }
}
