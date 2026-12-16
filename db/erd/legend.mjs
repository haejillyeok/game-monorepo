export function addLegend(html, colors) {
  const svg = /<svg viewBox="0 0 ([\d.]+) ([\d.]+)"[^>]*data-erd-ui="cards"[^>]*>/;
  const canvas = html.match(svg);
  const entries = [...html.matchAll(/data-legend-x="([\d.]+)" data-legend-baseline="([\d.]+)" data-legend-width="([\d.]+)"/g)];
  const marker = '<g data-legend="">';
  if (!canvas || !entries.length || !html.includes(marker)) {
    throw new Error("Archify의 ERD 범례를 확인하세요.");
  }

  const width = Number(canvas[1]);
  const height = Number(canvas[2]);
  const margin = Number(entries[0][1]);
  const [, left, baseline, lastWidth] = entries.at(-1).map(Number);
  const gap = 22;
  const itemWidth = 82;
  const rowHeight = 24;
  let x = left + lastWidth + gap;
  let y = baseline;
  const items = Object.entries(colors).map(([kind, color]) => {
    if (x + itemWidth > width - margin) {
      x = margin;
      y += rowHeight;
    }
    const item = `<rect x="${x}" y="${y - 10}" width="12" height="12" rx="3" fill="${color}"/>
      <text x="${x + 18}" y="${y}" class="t-primary" font-size="12" font-weight="600">${kind} 테이블</text>`;
    x += itemWidth + gap;
    return item;
  });
  const resized = canvas[0].replace(`0 0 ${canvas[1]} ${canvas[2]}`, `0 0 ${width} ${height + y - baseline}`);
  return html.replace(svg, () => resized).replace(marker, marker + "\n" + items.join("\n"));
}
