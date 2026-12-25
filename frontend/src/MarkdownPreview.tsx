import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface MarkdownPreviewProps {
  markdown: string;
  raw: boolean;
}

export default function MarkdownPreview({
  markdown,
  raw,
}: MarkdownPreviewProps) {
  if (raw) return <pre>{markdown}</pre>;

  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        a: ({ href, children }) => (
          <a href={href} target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        ),
        img: ({ alt }) => (
          <span className="preview-image-placeholder">
            {alt || "Image omitted from preview"}
          </span>
        ),
      }}
    >
      {markdown}
    </ReactMarkdown>
  );
}
