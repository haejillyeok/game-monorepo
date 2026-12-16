export default {
  // OpenNext가 Worker로 묶을 서버 코드와 의존성을 함께 출력한다.
  output: "standalone",
  async rewrites() {
    if (process.env.NODE_ENV !== "development") return [];
    const api = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};
