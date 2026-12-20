// Lectura de los archivos que el usuario elige o arrastra, carpetas incluidas.

/** Un archivo elegido para subir, con la ruta que se mostrará en los resultados. */
export interface PickedFile {
  file: File;
  path: string;   // "Disco/CD1/01.flac" si viene de una carpeta; si no, solo el nombre
}

/** Archivos de un <input type="file">, con o sin el atributo webkitdirectory. */
export function fromFileList(files: FileList): PickedFile[] {
  return Array.from(files).map((file) => ({ file, path: file.webkitRelativePath || file.name }));
}

/** Archivos arrastrados; si entre ellos hay carpetas, se recorren enteras. */
export async function fromDataTransfer(dataTransfer: DataTransfer): Promise<PickedFile[]> {
  // Las entradas hay que pedirlas antes del primer await: al terminar el
  // evento de soltar, el navegador vacía la lista de elementos arrastrados.
  const entries = Array.from(dataTransfer.items)
    .filter((item) => item.kind === "file")
    .map((item) => item.webkitGetAsEntry())
    .filter((entry): entry is FileSystemEntry => entry !== null);

  if (entries.length === 0) return fromFileList(dataTransfer.files);

  const nested = await Promise.all(entries.map((entry) => readEntry(entry, "")));
  return nested.flat();
}

/** Ignora los ocultos de cualquier nivel, como .DS_Store o los "._01.flac" de macOS. */
export function isHidden(path: string): boolean {
  return path.split("/").some((part) => part.startsWith("."));
}

async function readEntry(entry: FileSystemEntry, parentPath: string): Promise<PickedFile[]> {
  const path = parentPath ? `${parentPath}/${entry.name}` : entry.name;

  if (entry.isFile) {
    const file = await new Promise<File>((resolve, reject) =>
      (entry as FileSystemFileEntry).file(resolve, reject));
    return [{ file, path }];
  }
  if (entry.isDirectory) {
    const children = await readAllChildren((entry as FileSystemDirectoryEntry).createReader());
    const nested = await Promise.all(children.map((child) => readEntry(child, path)));
    return nested.flat();
  }
  return [];
}

// readEntries devuelve el contenido por tandas (Chrome, de 100 en 100), así
// que hay que llamarlo hasta que devuelva una tanda vacía.
async function readAllChildren(reader: FileSystemDirectoryReader): Promise<FileSystemEntry[]> {
  const children: FileSystemEntry[] = [];
  for (;;) {
    const batch = await new Promise<FileSystemEntry[]>((resolve, reject) => reader.readEntries(resolve, reject));
    if (batch.length === 0) return children;
    children.push(...batch);
  }
}
