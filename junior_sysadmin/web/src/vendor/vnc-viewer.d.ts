export interface VNCViewerInstance {
  connect(sessionId?: string): Promise<unknown>;
  disconnect(): void;
  destroy(): void;
}
export interface VNCViewerCtor {
  new (container: string | HTMLElement, options?: {
    basePath?: string; toolbar?: boolean; autoConnect?: boolean; reconnect?: boolean;
  }): VNCViewerInstance;
}
declare global {
  interface Window { VNCViewer: VNCViewerCtor; }
}
export {};
