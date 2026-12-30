import { NextRequest, NextResponse } from 'next/server';
import { createOwnerSession, verifyAccessKey, isOwner } from '@/lib/auth';
import { apiError } from '@/lib/api';

export async function GET() {
  return NextResponse.json({ authenticated: await isOwner() }, { headers: { 'Cache-Control': 'private, no-store' } });
}

export async function POST(request: NextRequest) {
  try {
    const body = await request.json().catch(() => null) as { accessKey?: unknown } | null;
    if (typeof body?.accessKey !== 'string' || body.accessKey.length > 256 || !verifyAccessKey(body.accessKey)) {
      await new Promise((resolve) => setTimeout(resolve, 350));
      return NextResponse.json({ error: 'Access key not accepted' }, { status: 401 });
    }
    await createOwnerSession();
    return NextResponse.json({ ok: true }, { headers: { 'Cache-Control': 'private, no-store' } });
  } catch (error) {
    return apiError(error);
  }
}
