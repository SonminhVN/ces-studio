
export async function save_file(name, blob) {
  const d = await globalThis.claude?.use?.("downloads");
  if (d) { await d.save({ filename: name, data: blob }); return; }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
export function own(name) {
  return globalThis.CES_FILES?.[name] ?? name;
}