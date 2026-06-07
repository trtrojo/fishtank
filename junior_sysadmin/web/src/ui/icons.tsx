const ICONS: Record<string, { fill?: string; stroke?: string; rx?: number }> = {
  play: { fill: "M5 3.4v9.2l7.5-4.6z" },
  stop: { fill: "M4.2 4.2h7.6v7.6h-7.6z", rx: 1 },
  reboot: { stroke: "M12.6 8a4.6 4.6 0 1 1-1.4-3.3M12.7 2.2v3h-3" },
  pause: { fill: "M4.5 3.5h2.2v9h-2.2zM9.3 3.5h2.2v9h-2.2z" },
  term: { stroke: "M3.6 5l3 3-3 3M8.8 11h3.6" },
  power: { stroke: "M8 2.6v5M5 4.6a4 4 0 1 0 6 0" },
  plus: { stroke: "M8 3.2v9.6M3.2 8h9.6" },
  refresh: { stroke: "M13 8a5 5 0 1 1-1.5-3.6M13 3v2.6h-2.6" },
  camera: { stroke: "M2.6 5.5h2l1-1.4h4.8l1 1.4h2v7H2.6zM8 11.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z" },
  lock: { stroke: "M4.6 7.2V5.4a3.4 3.4 0 0 1 6.8 0v1.8M3.6 7.2h8.8v6H3.6z" },
  trash: { stroke: "M3.4 4.4h9.2M6 4.4V3.2h4v1.2M4.6 4.4l.6 8.4h5.6l.6-8.4" },
  clone: { stroke: "M6 6h7v7H6zM3 3h7v3M3 3v7h3" },
  restore: { stroke: "M3 8a5 5 0 1 1 1.5 3.6M3 13v-2.6h2.6" },
  link: { stroke: "M6.5 9.5l3-3M7 5l1-1a2.4 2.4 0 0 1 3.4 3.4l-1 1M9 11l-1 1A2.4 2.4 0 0 1 4.6 8.6l1-1" },
  chevron: { stroke: "M5.5 4l4 4-4 4" },
  search: { stroke: "M7.2 12a4.8 4.8 0 1 0 0-9.6 4.8 4.8 0 0 0 0 9.6zM11 11l2.4 2.4" },
  check: { stroke: "M3.5 8.2l3 3 6-6.4" },
  x: { stroke: "M4 4l8 8M12 4l-8 8" },
};

export function SvgIcon({ name, size = 16, color = "currentColor", sw = 1.5 }: {
  name: string; size?: number; color?: string; sw?: number;
}) {
  const d = ICONS[name] || {};
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" style={{ display: "block", flex: "0 0 auto" }}>
      {d.fill && <path d={d.fill} fill={color} />}
      {d.stroke && <path d={d.stroke} stroke={color} strokeWidth={sw} strokeLinecap="round" strokeLinejoin="round" />}
    </svg>
  );
}
