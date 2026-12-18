import type { NextConfig } from "next";

const internalApiUrl =
  process.env.INTERNAL_API_URL || process.env.INTERNAL_API_BASE_URL || "http://api:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${internalApiUrl}/api/:path*`,
      },
      {
        source: "/study-media/:path*",
        destination: `${internalApiUrl}/study-media/:path*`,
      },
    ];
  },
};

export default nextConfig;
