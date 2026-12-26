/** @type {import('next').NextConfig} */
const nextConfig = {
  images: {
    unoptimized: true,
    remotePatterns: [
      { protocol: "https", hostname: "upload.wikimedia.org" },
      { protocol: "https", hostname: "images.unsplash.com" }
    ],
  },
  async rewrites() {
    const api = process.env.NEXT_PUBLIC_API_URL || "https://aiopen-gwnx.onrender.com";
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/mcp", destination: `${api}/mcp` },
    ];
  },
};

export default nextConfig;
