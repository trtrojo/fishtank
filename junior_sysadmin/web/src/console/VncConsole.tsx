import { useEffect, useRef } from "react";
import "../vendor/vnc-viewer.js"; // side effect: defines window.VNCViewer
import { api } from "../api/client";

export function VncConsole({ slug, consoleSeg, id }:
  { slug: string; consoleSeg: string; id: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const viewer = new window.VNCViewer(ref.current, {
      basePath: api.consoleBasePath(slug, consoleSeg, id), toolbar: false,
    });
    return () => viewer.destroy();
  }, [slug, consoleSeg, id]);
  return <div ref={ref} style={{ width: "100%", height: "100%" }} />;
}
