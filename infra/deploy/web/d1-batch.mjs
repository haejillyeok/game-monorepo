// GameApi 컨테이너가 보낸 내부 요청만 처리한다.
export async function executeBatch(request, env) {
  if (request.method !== "POST" || new URL(request.url).pathname !== "/batch") {
    return new Response(null, { status: 404 });
  }

  const { database, batch } = await request.json();
  if (!database || database !== env.DATABASE_ID || !Array.isArray(batch) || !batch.length) {
    return new Response(null, { status: 400 });
  }

  const statements = batch.map(({ sql, params }) => env.DB.prepare(sql).bind(...params));
  const [first] = await env.DB.batch(statements);
  return Response.json({ written: first.results.length > 0 });
}
