/// Địa chỉ một file đi kèm trang. Bản một file (mot_file.py) cất sẵn chúng trong CES_FILES.
export function own(name) {
  return globalThis.CES_FILES?.[name] ?? name;
}
