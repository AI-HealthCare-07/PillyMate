// PillyMate 2.0 Figma 파일(r57HpOQLNjFFFvQUR75Odr)의 색 변수를 웜 팔레트로 바꾸고 글꼴을 IBM Plex Sans KR로 돌리는 스크립트.
// Figma MCP use_figma로 한 번 실행하면 디자인 시스템 페이지와 화면 1줄(온보딩)이 HTML 시안과 같은 색이 된다.
// 2026-12-08: Starter 플랜 MCP 호출 한도에 걸려 아직 실행하지 못함.
const hex = h => { h = h.replace('#', ''); return { r: parseInt(h.slice(0, 2), 16) / 255, g: parseInt(h.slice(2, 4), 16) / 255, b: parseInt(h.slice(4, 6), 16) / 255 }; };
const map = {
  'primary/50': '#EEF1E4', 'primary/100': '#E1E7D2', 'primary/200': '#C5D0AE', 'primary/500': '#3D5535', 'primary/600': '#2F4429', 'primary/700': '#22301E',
  'gray/900': '#2B2520', 'gray/700': '#463E37', 'gray/600': '#5C544D', 'gray/500': '#6B6560', 'gray/400': '#8C857E', 'gray/300': '#BDB5AB', 'gray/200': '#DCD4C8', 'gray/100': '#E9E2D7', 'gray/50': '#F3EDE3',
  'bg/canvas': '#F8F5EF', 'bg/surface': '#FFFDF9',
  'slot/morning': '#B07A16', 'slot/morning-bg': '#FAF0DE', 'slot/lunch': '#B5653F', 'slot/lunch-bg': '#F6E7DC', 'slot/evening': '#7E6890', 'slot/evening-bg': '#EFE7F1', 'slot/bedtime': '#4B5468', 'slot/bedtime-bg': '#E7E6EA',
  'status/success': '#52654C', 'status/success-bg': '#E4EADC', 'status/warning': '#98651E', 'status/warning-bg': '#F9EBCB', 'status/danger': '#A3332C', 'status/danger-bg': '#F8E5E0',
  'ai/violet': '#7E6890', 'ai/bg': '#EFE7F1',
};
const vars = await figma.variables.getLocalVariablesAsync('COLOR'); let n = 0;
for (const v of vars) {
  if (!map[v.name]) continue;
  const col = await figma.variables.getVariableCollectionByIdAsync(v.variableCollectionId);
  v.setValueForMode(col.modes[0].modeId, hex(map[v.name])); n++;
}
for (const s of ['Regular', 'Medium', 'Bold']) await figma.loadFontAsync({ family: 'IBM Plex Sans KR', style: s });
const ts = await figma.getLocalTextStylesAsync();
for (const t of ts) t.fontName = { family: 'IBM Plex Sans KR', style: t.fontName.style === 'Black' ? 'Bold' : t.fontName.style };
// 마스코트 캡슐: 위 올리브, 아래 버터 (기존 로고와 같은 두 색)
const m = await figma.getNodeByIdAsync('2:207');
const cap = m.findOne(x => x.type === 'RECTANGLE');
const olive = { ...hex('#3D5535'), a: 1 }, butter = { ...hex('#F9E5BB'), a: 1 };
cap.fills = [{ type: 'GRADIENT_LINEAR', gradientTransform: [[0, 1, 0], [-1, 0, 1]], gradientStops: [{ position: 0, color: olive }, { position: 0.5, color: olive }, { position: 0.5, color: butter }, { position: 1, color: butter }] }];
cap.strokes = [{ type: 'SOLID', color: hex('#22301E') }];
return { varsUpdated: n, textStyles: ts.length };
