import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // Agents that ask for markdown get the markdown version of the home page.
  async rewrites() {
    return { beforeFiles: [{ source: "/", has: [{ type: "header", key: "accept", value: ".*text/markdown.*" }], destination: "/index.md" }] };
  },
  async headers() {
    return [
      { source: "/", headers: [{ key: "Link", value: '</llms.txt>; rel="describedby"; type="text/plain", </index.md>; rel="alternate"; type="text/markdown"' }, { key: "Vary", value: "Accept" }] },
      { source: "/:file(skill|docs|index).md", headers: [{ key: "Content-Type", value: "text/markdown; charset=utf-8" }] },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
