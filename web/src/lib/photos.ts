export interface PhotoEntry {
  key: string;
  wikiTitle: string;
  commonsFile?: string;
  label: string;
  credit: string;
}

const COMMONS_FILES = {
  chilliPaneer: "File:Chilly_Paneer_01.jpg",
  kadaiPaneer: "File:Kadai_Paneer_Recipe.JPG",
  quinoaSalad: "File:Healthy_quinoa_salad_with_dried_fruit.jpg",
  sproutsChaat: "File:Bhalla_Papri_Chaat_with_saunth_chutney.jpg",
  vegBiryani: "File:Vegetable_Biryani_IMG_001.jpg",
  muttonBiryani: "File:A_home_made_plate_of_mutton_biryani_served_with_chicken_kassa_cooked_in_the_bengali_style.jpg",
  eggBiryani: "File:Egg_Biryani_in_a_restaurant.jpg",
  paneerBiryani: "File:Biryani_in_Hyderabad.jpg",
  hakkaNoodles: "File:Chinese_Dishes_-_Dejavu_-_Meghalaya_-_DSC_005.jpg",
};

export const PHOTO_CATALOG: PhotoEntry[] = [
  // Exact multi-word dishes from dishes.json
  { key: "mysore masala dosa", wikiTitle: "Masala dosa", label: "Mysore Masala Dosa", credit: "Wikimedia Commons (CC)" },
  { key: "masala dosa", wikiTitle: "Masala dosa", label: "Masala Dosa", credit: "Wikimedia Commons (CC)" },
  { key: "medu vada", wikiTitle: "Medu vada", label: "Medu Vada", credit: "Wikimedia Commons (CC)" },
  { key: "idli sambar", wikiTitle: "Idli", label: "Idli Sambar", credit: "Wikimedia Commons (CC)" },
  { key: "rava upma", wikiTitle: "Upma", label: "Rava Upma", credit: "Wikimedia Commons (CC)" },
  { key: "lemon rice", wikiTitle: "Chitranna", label: "Lemon Rice", credit: "Wikimedia Commons (CC)" },
  { key: "chettinad", wikiTitle: "Chicken Chettinad", label: "Chettinad Chicken", credit: "Wikimedia Commons (CC)" },
  { key: "butter chicken", wikiTitle: "Butter chicken", label: "Butter Chicken", credit: "Wikimedia Commons (CC)" },
  { key: "dal makhani", wikiTitle: "Dal makhani", label: "Dal Makhani", credit: "Wikimedia Commons (CC)" },
  { key: "chole bhature", wikiTitle: "Chole bhature", label: "Chole Bhature", credit: "Wikimedia Commons (CC)" },
  { key: "rogan josh", wikiTitle: "Rogan josh", label: "Rogan Josh", credit: "Wikimedia Commons (CC)" },
  { key: "aloo paratha", wikiTitle: "Aloo paratha", label: "Aloo Paratha", credit: "Wikimedia Commons (CC)" },
  { key: "kadai paneer", wikiTitle: "Paneer", commonsFile: COMMONS_FILES.kadaiPaneer, label: "Kadai Paneer", credit: "Wikimedia Commons (CC)" },
  { key: "paneer butter masala", wikiTitle: "Paneer makhani", label: "Paneer Butter Masala", credit: "Wikimedia Commons (CC)" },
  { key: "chilli paneer", wikiTitle: "Paneer tikka", commonsFile: COMMONS_FILES.chilliPaneer, label: "Chilli Paneer", credit: "Wikimedia Commons (CC)" },
  { key: "paneer tikka", wikiTitle: "Paneer tikka", label: "Paneer Tikka Salad", credit: "Wikimedia Commons (CC)" },
  { key: "hyderabadi chicken biryani", wikiTitle: "Hyderabadi biryani", label: "Hyderabadi Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "mutton biryani", wikiTitle: "Biryani", commonsFile: COMMONS_FILES.muttonBiryani, label: "Mutton Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "egg biryani", wikiTitle: "Biryani", commonsFile: COMMONS_FILES.eggBiryani, label: "Egg Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "paneer biryani", wikiTitle: "Biryani", commonsFile: COMMONS_FILES.paneerBiryani, label: "Paneer Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "veg dum biryani", wikiTitle: "Biryani", commonsFile: COMMONS_FILES.vegBiryani, label: "Veg Dum Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "pav bhaji", wikiTitle: "Pav bhaji", label: "Pav Bhaji", credit: "Wikimedia Commons (CC)" },
  { key: "vada pav", wikiTitle: "Vada pav", label: "Vada Pav", credit: "Wikimedia Commons (CC)" },
  { key: "pani puri", wikiTitle: "Panipuri", label: "Pani Puri", credit: "Wikimedia Commons (CC)" },
  { key: "bhel puri", wikiTitle: "Bhelpuri", label: "Bhel Puri", credit: "Wikimedia Commons (CC)" },
  { key: "kathi roll", wikiTitle: "Kati roll", label: "Chicken Kathi Roll", credit: "Wikimedia Commons (CC)" },
  { key: "fried rice", wikiTitle: "Nasi goreng", label: "Fried Rice", credit: "Wikimedia Commons (CC)" },
  { key: "hakka", wikiTitle: "Chow mein", commonsFile: COMMONS_FILES.hakkaNoodles, label: "Veg Hakka Noodles", credit: "Wikimedia Commons (CC)" },
  { key: "kung pao", wikiTitle: "Kung Pao chicken", label: "Kung Pao Chicken", credit: "Wikimedia Commons (CC)" },
  { key: "manchurian", wikiTitle: "Manchurian (dish)", label: "Veg Manchurian", credit: "Wikimedia Commons (CC)" },
  { key: "gulab jamun", wikiTitle: "Gulab jamun", label: "Gulab Jamun", credit: "Wikimedia Commons (CC)" },
  { key: "fruit custard", wikiTitle: "Custard", label: "Fruit Custard", credit: "Wikimedia Commons (CC)" },
  { key: "brownie", wikiTitle: "Chocolate brownie", label: "Chocolate Brownie", credit: "Wikimedia Commons (CC)" },
  { key: "chikki", wikiTitle: "Chikki", label: "Peanut Chikki", credit: "Wikimedia Commons (CC)" },
  { key: "jeera rice", wikiTitle: "Jeera rice", label: "Jeera Rice", credit: "Wikimedia Commons (CC)" },
  { key: "crab masala", wikiTitle: "Crab curry", label: "Crab Masala", credit: "Wikimedia Commons (CC)" },
  { key: "fish fry", wikiTitle: "Fish fry", label: "Fish Fry", credit: "Wikimedia Commons (CC)" },
  { key: "prawn curry", wikiTitle: "Shrimp curry", label: "Prawn Curry", credit: "Wikimedia Commons (CC)" },
  { key: "grilled chicken bowl", wikiTitle: "Buddha bowl", label: "Grilled Chicken Bowl", credit: "Wikimedia Commons (CC)" },
  { key: "millet khichdi", wikiTitle: "Khichdi (dish)", label: "Millet Khichdi", credit: "Wikimedia Commons (CC)" },
  { key: "quinoa salad", wikiTitle: "Salad", commonsFile: COMMONS_FILES.quinoaSalad, label: "Quinoa Salad", credit: "Wikimedia Commons (CC)" },
  { key: "sprouts chaat", wikiTitle: "Chaat", commonsFile: COMMONS_FILES.sproutsChaat, label: "Sprouts Chaat", credit: "Wikimedia Commons (CC)" },
  { key: "veg thali", wikiTitle: "Sadya", label: "Veg Thali", credit: "Wikimedia Commons (CC)" },
  // General dish keywords
  { key: "dosa", wikiTitle: "Dosa", label: "Dosa", credit: "Wikimedia Commons (CC)" },
  { key: "idli", wikiTitle: "Idli", label: "Idli", credit: "Wikimedia Commons (CC)" },
  { key: "upma", wikiTitle: "Upma", label: "Upma", credit: "Wikimedia Commons (CC)" },
  { key: "vada", wikiTitle: "Medu vada", label: "Vada", credit: "Wikimedia Commons (CC)" },
  { key: "biryani", wikiTitle: "Biryani", label: "Biryani", credit: "Wikimedia Commons (CC)" },
  { key: "paneer", wikiTitle: "Paneer tikka", label: "Paneer", credit: "Wikimedia Commons (CC)" },
  { key: "tikka", wikiTitle: "Chicken tikka", label: "Tikka", credit: "Wikimedia Commons (CC)" },
  { key: "kebab", wikiTitle: "Kebab", label: "Kebab", credit: "Wikimedia Commons (CC)" },
  { key: "naan", wikiTitle: "Naan", label: "Naan", credit: "Wikimedia Commons (CC)" },
  { key: "paratha", wikiTitle: "Aloo paratha", label: "Paratha", credit: "Wikimedia Commons (CC)" },
  { key: "dal", wikiTitle: "Dal makhani", label: "Dal", credit: "Wikimedia Commons (CC)" },
  { key: "crab", wikiTitle: "Crab curry", label: "Crab", credit: "Wikimedia Commons (CC)" },
  { key: "prawn", wikiTitle: "Shrimp curry", label: "Prawns", credit: "Wikimedia Commons (CC)" },
  { key: "fish", wikiTitle: "Fish fry", label: "Fish", credit: "Wikimedia Commons (CC)" },
  { key: "noodle", wikiTitle: "Chow mein", label: "Noodles", credit: "Wikimedia Commons (CC)" },
  { key: "dabeli", wikiTitle: "Dabeli", label: "Dabeli", credit: "Wikimedia Commons (CC)" },
  { key: "samosa", wikiTitle: "Samosa", label: "Samosa", credit: "Wikimedia Commons (CC)" },
  { key: "chaat", wikiTitle: "Chaat", label: "Chaat", credit: "Wikimedia Commons (CC)" },
  { key: "khichdi", wikiTitle: "Khichdi (dish)", label: "Khichdi", credit: "Wikimedia Commons (CC)" },
  { key: "salad", wikiTitle: "Salad", label: "Salad", credit: "Wikimedia Commons (CC)" },
  { key: "rasmalai", wikiTitle: "Ras malai", label: "Rasmalai", credit: "Wikimedia Commons (CC)" },
  { key: "kulfi", wikiTitle: "Kulfi", label: "Kulfi", credit: "Wikimedia Commons (CC)" },
  { key: "ice cream", wikiTitle: "Ice cream", label: "Ice Cream", credit: "Wikimedia Commons (CC)" },
];

type PoolItem = { wikiTitle: string; commonsFile?: string };

export const CUISINE_POOLS: Record<string, PoolItem[]> = {
  "Biryani": [
    { wikiTitle: "Hyderabadi biryani" },
    { wikiTitle: "Biryani", commonsFile: COMMONS_FILES.vegBiryani },
    { wikiTitle: "Biryani", commonsFile: COMMONS_FILES.muttonBiryani },
    { wikiTitle: "Biryani", commonsFile: COMMONS_FILES.eggBiryani },
    { wikiTitle: "Biryani", commonsFile: COMMONS_FILES.paneerBiryani },
  ],
  "South Indian": [
    { wikiTitle: "Masala dosa" },
    { wikiTitle: "Idli" },
    { wikiTitle: "Medu vada" },
    { wikiTitle: "Upma" },
    { wikiTitle: "Chicken Chettinad" },
  ],
  "North Indian": [
    { wikiTitle: "Butter chicken" },
    { wikiTitle: "Paneer tikka" },
    { wikiTitle: "Dal makhani" },
    { wikiTitle: "Chole bhature" },
    { wikiTitle: "Rogan josh" },
    { wikiTitle: "Aloo paratha" },
  ],
  "Chinese": [
    { wikiTitle: "Nasi goreng" },
    { wikiTitle: "Chow mein", commonsFile: COMMONS_FILES.hakkaNoodles },
    { wikiTitle: "Manchurian (dish)" },
    { wikiTitle: "Kung Pao chicken" },
    { wikiTitle: "Paneer tikka", commonsFile: COMMONS_FILES.chilliPaneer },
  ],
  "Street Food": [
    { wikiTitle: "Pav bhaji" },
    { wikiTitle: "Panipuri" },
    { wikiTitle: "Bhelpuri" },
    { wikiTitle: "Dabeli" },
    { wikiTitle: "Vada pav" },
    { wikiTitle: "Kati roll" },
  ],
  "Healthy": [
    { wikiTitle: "Buddha bowl" },
    { wikiTitle: "Salad", commonsFile: COMMONS_FILES.quinoaSalad },
    { wikiTitle: "Khichdi (dish)" },
    { wikiTitle: "Sadya" },
    { wikiTitle: "Chaat", commonsFile: COMMONS_FILES.sproutsChaat },
  ],
  "Seafood": [
    { wikiTitle: "Fish fry" },
    { wikiTitle: "Shrimp curry" },
    { wikiTitle: "Crab curry" },
  ],
  "Desserts": [
    { wikiTitle: "Gulab jamun" },
    { wikiTitle: "Ras malai" },
    { wikiTitle: "Chocolate brownie" },
    { wikiTitle: "Custard" },
    { wikiTitle: "Chikki" },
  ],
};

export const HERO_WIKI_TITLE = "Sadya";

const wikiCache = new Map<string, Promise<string | null>>();
const commonsCache = new Map<string, Promise<string | null>>();

function hashSeed(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}

export function matchPhotoEntry(...texts: (string | undefined)[]): PhotoEntry {
  for (const t of texts) {
    if (!t) continue;
    const poolKey = Object.keys(CUISINE_POOLS).find((c) => c.toLowerCase() === t.trim().toLowerCase());
    if (poolKey) {
      const pool = CUISINE_POOLS[poolKey];
      const seed = texts.filter(Boolean).join("|");
      const pick = pool[hashSeed(seed) % pool.length];
      return {
        key: poolKey.toLowerCase(),
        wikiTitle: pick.wikiTitle,
        commonsFile: pick.commonsFile,
        label: poolKey,
        credit: "Wikimedia Commons (CC)",
      };
    }
  }
  for (const t of texts) {
    if (!t) continue;
    const hit = PHOTO_CATALOG.find((p) => new RegExp(`\\b${p.key}`, "i").test(t));
    if (hit) return hit;
  }
  return { key: "thali", wikiTitle: "Sadya", label: "Indian meal", credit: "Wikimedia Commons (CC)" };
}

export function fetchWikiThumb(title: string): Promise<string | null> {
  if (!wikiCache.has(title)) {
    wikiCache.set(
      title,
      fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title)}`)
        .then((r) => (r.ok ? r.json() : ({} as any)))
        .then((j: any) => (typeof j?.thumbnail?.source === "string" ? j.thumbnail.source : null))
        .catch(() => null)
    );
  }
  return wikiCache.get(title)!;
}

export function fetchCommonsThumb(fileTitle: string): Promise<string | null> {
  if (!commonsCache.has(fileTitle)) {
    const qs = new URLSearchParams({
      action: "query",
      format: "json",
      origin: "*",
      titles: fileTitle,
      prop: "imageinfo",
      iiprop: "url",
      iiurlwidth: "500",
    });
    commonsCache.set(
      fileTitle,
      fetch(`https://commons.wikimedia.org/w/api.php?${qs.toString()}`)
        .then((r) => (r.ok ? r.json() : ({} as any)))
        .then((j: any) => {
          const pages = j?.query?.pages || {};
          const first = Object.values(pages)[0] as any;
          const u = first?.imageinfo?.[0]?.thumburl || first?.imageinfo?.[0]?.url;
          return typeof u === "string" ? u : null;
        })
        .catch(() => null)
    );
  }
  return commonsCache.get(fileTitle)!;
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
