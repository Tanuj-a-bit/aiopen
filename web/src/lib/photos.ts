export interface PhotoEntry {
  key: string;
  wikiTitle: string;
  label: string;
  credit: string;
}

export const PHOTO_CATALOG: PhotoEntry[] = [
  { key: "biryani", wikiTitle: "Biryani", label: "Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "south indian", wikiTitle: "South Indian cuisine", label: "South Indian", credit: "Wikimedia Commons (CC)" },
  { key: "north indian", wikiTitle: "North Indian cuisine", label: "North Indian", credit: "Wikimedia Commons (CC)" },
  { key: "chinese", wikiTitle: "Indian Chinese cuisine", label: "Chinese", credit: "Wikimedia Commons (CC)" },
  { key: "dessert", wikiTitle: "Dessert", label: "Desserts", credit: "Wikimedia Commons (CC)" },
  { key: "street food", wikiTitle: "Chaat", label: "Street Food", credit: "Wikimedia Commons (CC)" },
  { key: "healthy", wikiTitle: "Salad", label: "Healthy", credit: "Wikimedia Commons (CC)" },
  { key: "seafood", wikiTitle: "Seafood", label: "Seafood", credit: "Wikimedia Commons (CC)" },
  { key: "dosa", wikiTitle: "Dosa", label: "Dosa", credit: "Wikimedia Commons (CC)" },
  { key: "idli", wikiTitle: "Idli", label: "Idli", credit: "Wikimedia Commons (CC)" },
  { key: "paneer", wikiTitle: "Paneer tikka", label: "Paneer", credit: "Wikimedia Commons (CC)" },
  { key: "butter chicken", wikiTitle: "Butter chicken", label: "Butter Chicken", credit: "Wikimedia Commons (CC)" },
  { key: "fried rice", wikiTitle: "Fried rice", label: "Fried Rice", credit: "Wikimedia Commons (CC)" },
  { key: "noodle", wikiTitle: "Chow mein", label: "Noodles", credit: "Wikimedia Commons (CC)" },
  { key: "momo", wikiTitle: "Momo (food)", label: "Momos", credit: "Wikimedia Commons (CC)" },
  { key: "samosa", wikiTitle: "Samosa", label: "Samosa", credit: "Wikimedia Commons (CC)" },
  { key: "gulab", wikiTitle: "Gulab jamun", label: "Gulab Jamun", credit: "Wikimedia Commons (CC)" },
  { key: "rasmalai", wikiTitle: "Ras malai", label: "Rasmalai", credit: "Wikimedia Commons (CC)" },
  { key: "kulfi", wikiTitle: "Kulfi", label: "Kulfi", credit: "Wikimedia Commons (CC)" },
  { key: "ice cream", wikiTitle: "Ice cream", label: "Ice Cream", credit: "Wikimedia Commons (CC)" },
  { key: "kebab", wikiTitle: "Kebab", label: "Kebab", credit: "Wikimedia Commons (CC)" },
  { key: "tikka", wikiTitle: "Chicken tikka", label: "Tikka", credit: "Wikimedia Commons (CC)" },
  { key: "naan", wikiTitle: "Naan", label: "Naan", credit: "Wikimedia Commons (CC)" },
  { key: "paratha", wikiTitle: "Paratha", label: "Paratha", credit: "Wikimedia Commons (CC)" },
  { key: "dal", wikiTitle: "Dal", label: "Dal", credit: "Wikimedia Commons (CC)" },
  { key: "prawn", wikiTitle: "Shrimp", label: "Prawns", credit: "Wikimedia Commons (CC)" },
  { key: "fish", wikiTitle: "Fish curry", label: "Fish Curry", credit: "Wikimedia Commons (CC)" },
  { key: "chaat", wikiTitle: "Chaat", label: "Chaat", credit: "Wikimedia Commons (CC)" },
  { key: "salad", wikiTitle: "Salad", label: "Salad", credit: "Wikimedia Commons (CC)" },
  { key: "coffee", wikiTitle: "Coffee", label: "Coffee", credit: "Wikimedia Commons (CC)" },
];

export const HERO_WIKI_TITLE = "Thali";

const cache = new Map<string, Promise<string | null>>();

export function matchPhotoEntry(...texts: (string | undefined)[]): PhotoEntry {
  for (const t of texts) {
    if (!t) continue;
    const hit = PHOTO_CATALOG.find((p) => new RegExp(`\\b${p.key}`, "i").test(t));
    if (hit) return hit;
  }
  return { key: "thali", wikiTitle: "Thali", label: "Indian meal", credit: "Wikimedia Commons (CC)" };
}

export function fetchWikiThumb(title: string): Promise<string | null> {
  if (!cache.has(title)) {
    cache.set(
      title,
      fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title)}`)
        .then((r) => (r.ok ? r.json() : ({} as any)))
        .then((j: any) => (typeof j?.thumbnail?.source === "string" ? j.thumbnail.source : null))
        .catch(() => null)
    );
  }
  return cache.get(title)!;
}

export const CATEGORIES = [
  "Biryani",
  "South Indian",
  "North Indian",
  "Chinese",
  "Street Food",
  "Healthy",
  "Seafood",
  "Desserts",
];
