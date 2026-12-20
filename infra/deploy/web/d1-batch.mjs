// GameApi 컨테이너가 보낸 내부 요청만 처리한다.
export async function executeBatch(request, env) {
  if (request.method !== "POST" || new URL(request.url).pathname !== "/batch") {
    return new Response(null, { status: 404 });
  }

  const { database, batch, individual, sharedSql } = await request.json();
  if (!database || database !== env.DATABASE_ID || !Array.isArray(batch) || !batch.length) {
    return new Response(null, { status: 400 });
  }

  let statements;
  if (sharedSql !== undefined) {
    if (individual !== true || typeof sharedSql !== "string" || !sharedSql || !batch.every(Array.isArray)) {
      return new Response(null, { status: 400 });
    }
    const prepared = env.DB.prepare(sharedSql);
    statements = batch.map(params => prepared.bind(...params));
  } else {
    statements = batch.map(({ sql, params }) => env.DB.prepare(sql).bind(...params));
  }
  const replies = await env.DB.batch(statements);
  if (individual === true) {
    return Response.json({ sharedSql: true, results: replies.map(reply => reply.results.length > 0) });
  }
  return Response.json({ written: replies[0].results.length > 0 });
}
