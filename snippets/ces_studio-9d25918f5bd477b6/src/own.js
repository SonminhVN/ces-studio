/// Địa chỉ một file đi kèm trang, kèm mã phiên bản. Bản một file (mot_file.py) cất sẵn chúng trong CES_FILES.
export function own(name) {
  return globalThis.CES_FILES?.[name] ?? (globalThis.CES_V ? `${name}?v=${CES_V}` : name);
}
