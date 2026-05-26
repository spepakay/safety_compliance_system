/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    return [
      {
        // Proxy HLS stream requests to the FastAPI backend.
        // This makes the requests same-origin from the browser's perspective,
        // eliminating CORS issues that block hls.js from fetching .ts segments.
        source: "/api/stream/:path*",
        destination: "http://localhost:8000/api/stream/:path*",
      },
    ];
  },
};

export default nextConfig;
