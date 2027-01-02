/** Préparation des images importées dans un modèle de document. */

/** Limite du serveur, en caractères (`_MAX_IMAGE` dans `documents/design.py`). */
const MAX_LENGTH = 2_000_000;
/** Plus grand côté gardé : net à l'impression sur toute la largeur de la page. */
const MAX_SIDE = 1600;

export interface ReadyImage {
  src: string;
  width: number;
  height: number;
}

/** Image PNG ou JPEG réduite si besoin. Lève une erreur à afficher telle quelle. */
export async function readImage(file: File, maxSide = MAX_SIDE): Promise<ReadyImage> {
  if (!["image/png", "image/jpeg"].includes(file.type)) {
    throw new Error("Choisissez une image PNG ou JPG.");
  }
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    throw new Error("Cette image ne peut pas être lue.");
  }
  let side = Math.min(maxSide, Math.max(bitmap.width, bitmap.height));
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const ratio = side / Math.max(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * ratio));
    canvas.height = Math.max(1, Math.round(bitmap.height * ratio));
    canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const src = canvas.toDataURL(file.type, 0.9);
    if (src.length <= MAX_LENGTH) {
      return { src, width: canvas.width, height: canvas.height };
    }
    side *= 0.7;
  }
  throw new Error("Cette image est trop lourde. Réduisez-la puis réessayez.");
}
