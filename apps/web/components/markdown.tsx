"use client";

import type { Components } from "react-markdown";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import { safeMarkdownUrl } from "@/lib/markdown";

const blockComponents: Components = {
  h1: ({ children }) => <h2>{children}</h2>,
};

const inlineComponents: Components = {
  ...blockComponents,
  p: ({ children }) => <span>{children}</span>,
};

export function Markdown({
  source,
  inline = false,
  className,
}: {
  source: string;
  inline?: boolean;
  className?: string;
}) {
  const classes = ["markdown", inline ? "markdown-inline" : null, className].filter(Boolean).join(" ");
  return (
    <div className={classes}>
      <ReactMarkdown
        skipHtml
        urlTransform={safeMarkdownUrl}
        rehypePlugins={[rehypeSanitize]}
        components={inline ? inlineComponents : blockComponents}
      >
        {source}
      </ReactMarkdown>
    </div>
  );
}
