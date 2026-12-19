import type { NextConfig } from "next";

// The isolated dev harness (scripts/dev/serve.py) runs a private copy of this app
// from .local/<project>/web and pins Turbopack's workspace root to that copy.
const workspaceRoot = process.env.SKILLFORGE_WORKSPACE_ROOT;

const nextConfig: NextConfig = {
  // Development only: the default bottom-left badge covers the sidebar's Sign out button.
  devIndicators: { position: "bottom-right" },
  ...(workspaceRoot ? { turbopack: { root: workspaceRoot } } : {}),
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${process.env.SKILLFORGE_API_URL || "http://127.0.0.1:8000"}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
