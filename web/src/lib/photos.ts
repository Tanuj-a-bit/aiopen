export interface PhotoEntry {
  key: string;
  wikiTitle: string;
  label: string;
  credit: string;
}

export const PHOTO_CATALOG: PhotoEntry[] = [
  // Specific multi-word dishes first
  { key: "mysore masala dosa", wikiTitle: "Masala dosa", label: "Mysore Masala Dosa", credit: "Wikimedia Commons (CC)" },
  { key: "masala dosa", wikiTitle: "Masala dosa", label: "Masala Dosa", credit: "Wikimedia Commons (CC)" },
  { key: "medu vada", wikiTitle: "Medu vada", label: "Medu Vada", credit: "Wikimedia Commons (CC)" },
  { key: "idli sambar", wikiTitle: "Idli", label: "Idli Sambar", credit: "Wikimedia Commons (CC)" },
  { key: "rava upma", wikiTitle: "Upma", label: "Rava Upma", credit: "Wikimedia Commons (CC)" },
  { key: "lemon rice", wikiTitle: "Chitranna", label: "Lemon Rice", credit: "Wikimedia Commons (CC)" },
  { key: "chettinad", wikiTitle: "Chicken Chettinad", label: "Chettinad", credit: "Wikimedia Commons (CC)" },
  { key: "butter chicken", wikiTitle: "Butter chicken", label: "Butter Chicken", credit: "Wikimedia Commons (CC)" },
  { key: "dal makhani", wikiTitle: "Dal makhani", label: "Dal Makhani", credit: "Wikimedia Commons (CC)" },
  { key: "chole bhature", wikiTitle: "Chole bhature", label: "Chole Bhature", credit: "Wikimedia Commons (CC)" },
  { key: "rogan josh", wikiTitle: "Rogan josh", label: "Rogan Josh", credit: "Wikimedia Commons (CC)" },
  { key: "aloo paratha", wikiTitle: "Aloo paratha", label: "Aloo Paratha", credit: "Wikimedia Commons (CC)" },
  { key: "kadai paneer", wikiTitle: "Karahi", label: "Kadai Paneer", credit: "Wikimedia Commons (CC)" },
  { key: "hyderabadi", wikiTitle: "Hyderabadi biryani", label: "Hyderabadi Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "mutton biryani", wikiTitle: "Biryani", label: "Mutton Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "chicken biryani", wikiTitle: "Biryani", label: "Chicken Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "pav bhaji", wikiTitle: "Pav bhaji", label: "Pav Bhaji", credit: "Wikimedia Commons (CC)" },
  { key: "pani puri", wikiTitle: "Panipuri", label: "Pani Puri", credit: "Wikimedia Commons (CC)" },
  { key: "bhel puri", wikiTitle: "Bhelpuri", label: "Bhel Puri", credit: "Wikimedia Commons (CC)" },
  { key: "kathi roll", wikiTitle: "Kati roll", label: "Kathi Roll", credit: "Wikimedia Commons (CC)" },
  { key: "fried rice", wikiTitle: "Fried rice", label: "Fried Rice", credit: "Wikimedia Commons (CC)" },
  { key: "hakka", wikiTitle: "Chow mein", label: "Hakka Noodles", credit: "Wikimedia Commons (CC)" },
  { key: "kung pao", wikiTitle: "Kung Pao chicken", label: "Kung Pao", credit: "Wikimedia Commons (CC)" },
  { key: "manchurian", wikiTitle: "Manchurian (dish)", label: "Manchurian", credit: "Wikimedia Commons (CC)" },
  { key: "gulab jamun", wikiTitle: "Gulab jamun", label: "Gulab Jamun", credit: "Wikimedia Commons (CC)" },
  { key: "fruit custard", wikiTitle: "Custard", label: "Fruit Custard", credit: "Wikimedia Commons (CC)" },
  { key: "brownie", wikiTitle: "Chocolate brownie", label: "Chocolate Brownie", credit: "Wikimedia Commons (CC)" },
  { key: "chikki", wikiTitle: "Chikki", label: "Peanut Chikki", credit: "Wikimedia Commons (CC)" },
  { key: "jeera rice", wikiTitle: "Jeera rice", label: "Jeera Rice", credit: "Wikimedia Commons (CC)" },
  // Single-word dishes
  { key: "dosa", wikiTitle: "Dosa", label: "Dosa", credit: "Wikimedia Commons (CC)" },
  { key: "idli", wikiTitle: "Idli", label: "Idli", credit: "Wikimedia Commons (CC)" },
  { key: "upma", wikiTitle: "Upma", label: "Upma", credit: "Wikimedia Commons (CC)" },
  { key: "vada", wikiTitle: "Vada (food)", label: "Vada", credit: "Wikimedia Commons (CC)" },
  { key: "biryani", wikiTitle: "Biryani", label: "Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "paneer", wikiTitle: "Paneer tikka", label: "Paneer", credit: "Wikimedia Commons (CC)" },
  { key: "tikka", wikiTitle: "Chicken tikka", label: "Tikka", credit: "Wikimedia Commons (CC)" },
  { key: "kebab", wikiTitle: "Kebab", label: "Kebab", credit: "Wikimedia Commons (CC)" },
  { key: "naan", wikiTitle: "Naan", label: "Naan", credit: "Wikimedia Commons (CC)" },
  { key: "paratha", wikiTitle: "Paratha", label: "Paratha", credit: "Wikimedia Commons (CC)" },
  { key: "dal", wikiTitle: "Dal", label: "Dal", credit: "Wikimedia Commons (CC)" },
  { key: "crab", wikiTitle: "Crab", label: "Crab", credit: "Wikimedia Commons (CC)" },
  { key: "prawn", wikiTitle: "Shrimp", label: "Prawns", credit: "Wikimedia Commons (CC)" },
  { key: "fish", wikiTitle: "Fish curry", label: "Fish Curry", credit: "Wikimedia Commons (CC)" },
  { key: "noodle", wikiTitle: "Chow mein", label: "Noodles", credit: "Wikimedia Commons (CC)" },
  { key: "momo", wikiTitle: "Momo (food)", label: "Momos", credit: "Wikimedia Commons (CC)" },
  { key: "dabeli", wikiTitle: "Dabeli", label: "Dabeli", credit: "Wikimedia Commons (CC)" },
  { key: "samosa", wikiTitle: "Samosa", label: "Samosa", credit: "Wikimedia Commons (CC)" },
  { key: "chaat", wikiTitle: "Chaat", label: "Chaat", credit: "Wikimedia Commons (CC)" },
  { key: "khichdi", wikiTitle: "Khichdi (dish)", label: "Khichdi", credit: "Wikimedia Commons (CC)" },
  { key: "quinoa", wikiTitle: "Quinoa", label: "Quinoa", credit: "Wikimedia Commons (CC)" },
  { key: "millet", wikiTitle: "Millet", label: "Millet Bowl", credit: "Wikimedia Commons (CC)" },
  { key: "sprout", wikiTitle: "Sprouting", label: "Sprouts", credit: "Wikimedia Commons (CC)" },
  { key: "salad", wikiTitle: "Salad", label: "Salad", credit: "Wikimedia Commons (CC)" },
  { key: "rasmalai", wikiTitle: "Ras malai", label: "Rasmalai", credit: "Wikimedia Commons (CC)" },
  { key: "kulfi", wikiTitle: "Kulfi", label: "Kulfi", credit: "Wikimedia Commons (CC)" },
  { key: "ice cream", wikiTitle: "Ice cream", label: "Ice Cream", credit: "Wikimedia Commons (CC)" },
  { key: "lassi", wikiTitle: "Lassi", label: "Lassi", credit: "Wikimedia Commons (CC)" },
  { key: "coffee", wikiTitle: "Coffee", label: "Coffee", credit: "Wikimedia Commons (CC)" },
  { key: "curry", wikiTitle: "Indian cuisine", label: "Curry", credit: "Wikimedia Commons (CC)" },
];

// Rich pool of Wikimedia Commons photos per cuisine so restaurant cards look varied
export const CUISINE_POOLS: Record<string, string[]> = {
  "Biryani": ["Biryani", "Hyderabadi biryani", "Pilaf", "Jeera rice"],
  "South Indian": ["Masala dosa", "Idli", "Medu vada", "Upma", "Chicken Chettinad"],
  "North Indian": ["Butter chicken", "Paneer tikka", "Dal makhani", "Chole bhature", "Rogan josh", "Aloo paratha"],
  "Chinese": ["Indian Chinese cuisine", "Fried rice", "Chow mein", "Manchurian (dish)", "Kung Pao chicken"],
  "Street Food": ["Pav bhaji", "Panipuri", "Bhelpuri", "Dabeli", "Samosa", "Kati roll"],
  "Healthy": ["Salad", "Khichdi (dish)", "Quinoa", "Sprouting", "Buddha bowl"],
  "Seafood": ["Fish curry", "Shrimp", "Crab", "Seafood"],
  "Desserts": ["Gulab jamun", "Ras malai", "Kulfi", "Chocolate brownie", "Custard"],
};

export const HERO_WIKI_TITLE = "Thali";

const cache = new Map<string, Promise<string | null>>();

function hashSeed(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}

export function matchPhotoEntry(...texts: (string | undefined)[]): PhotoEntry {
  // Exact cuisine match uses CUISINE_POOLS with a deterministic hash across all texts (e.g. restaurant name)
  for (const t of texts) {
    if (!t) continue;
    const poolKey = Object.keys(CUISINE_POOLS).find((c) => c.toLowerCase() === t.trim().toLowerCase());
    if (poolKey) {
      const pool = CUISINE_POOLS[poolKey];
      const seed = texts.filter(Boolean).join("|");
      const title = pool[hashSeed(seed) % pool.length];
      return { key: poolKey.toLowerCase(), wikiTitle: title, label: poolKey, credit: "Wikimedia Commons (CC)" };
    }
  }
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
