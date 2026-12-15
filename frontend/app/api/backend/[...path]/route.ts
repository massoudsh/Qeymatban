import { NextRequest, NextResponse } from "next/server";

// Only these backend paths may be reached through the browser-facing proxy.
// Everything else stays server-side, so the BFF cannot be used as an open relay.
const GET_ALLOWED = [/^model\/accuracy$/, /^neighborhoods\/[^/]+\/trend$/, /^valuations\/[^/]+\/report$/];
const POST_ALLOWED = [/^decisions$/, /^valuations\/[^/]+\/(feedback|review)$/];

function isAllowed(path: string, method: string): boolean {
  const rules = method === "POST" ? POST_ALLOWED : GET_ALLOWED;
  return rules.some((rule) => rule.test(path));
}

async function forward(request: NextRequest, segments: string[]) {
  const path = segments.join("/");
  if (!isAllowed(path, request.method)) {
    return NextResponse.json({ detail: "مسیر پشتیبانی نمی‌شود" }, { status: 404 });
  }

  const apiUrl = process.env.QEYMATBAN_API_URL ?? "http://localhost:8000";
  const query = request.nextUrl.search;
  try {
    const response = await fetch(`${apiUrl}/v1/${path}${query}`, {
      method: request.method,
      headers: {
        "Content-Type": "application/json",
        ...(process.env.QEYMATBAN_API_KEY ? { "X-API-Key": process.env.QEYMATBAN_API_KEY } : {}),
      },
      body: request.method === "POST" ? await request.text() : undefined,
      cache: "no-store",
    });
    return new NextResponse(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type": response.headers.get("content-type") ?? "application/json",
        ...(response.headers.get("content-disposition")
          ? { "Content-Disposition": response.headers.get("content-disposition") as string }
          : {}),
      },
    });
  } catch {
    return NextResponse.json({ detail: "سرویس ارزش‌گذاری در دسترس نیست" }, { status: 503 });
  }
}

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  return forward(request, path);
}

export async function POST(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  return forward(request, path);
}
