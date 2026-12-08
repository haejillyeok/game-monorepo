import { D1Database } from "@pulumi/cloudflare/index.js";

export function createDatabase(accountId, name) {
  return new D1Database(
    "database",
    { accountId, name, primaryLocationHint: "apac" },
    { protect: true },
  );
}
