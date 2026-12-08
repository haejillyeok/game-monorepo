import { R2Bucket } from "@pulumi/cloudflare/index.js";

export function registerStateBucket(accountId) {
  const bucketName = "haejillyeok-pulumi-state";
  new R2Bucket("state", {
    accountId, name: bucketName, jurisdiction: "default", storageClass: "Standard",
  }, { import: `${accountId}/${bucketName}/default`, protect: true, retainOnDelete: true });
}
