"use client";

import React, { useEffect, useState } from "react";
import { Utensils } from "lucide-react";
import { fetchWikiThumb, matchPhotoEntry } from "@/lib/photos";

interface FoodPhotoProps {
  texts: (string | undefined)[];
  alt: string;
  className?: string;
  showCredit?: boolean;
}

export function FoodPhoto({ texts, alt, className = "", showCredit = false }: FoodPhotoProps) {
  const entry = matchPhotoEntry(...texts);
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    setFailed(false);
    fetchWikiThumb(entry.wikiTitle).then((url) => {
      if (active) setSrc(url);
    });
    return () => {
      active = false;
    };
  }, [entry.wikiTitle]);

  return (
    <div className={`relative overflow-hidden bg-brand-soft flex items-center justify-center ${className}`}>
      {src && !failed ? (
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onError={() => setFailed(true)}
          className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
        />
      ) : (
        <div className="flex flex-col items-center justify-center text-brand/70">
          <Utensils className="h-7 w-7" />
        </div>
      )}
      {showCredit && src && !failed && (
        <span className="absolute bottom-1.5 right-1.5 rounded bg-black/55 px-1.5 py-0.5 text-[10px] text-white backdrop-blur-sm">
          Wikimedia Commons
        </span>
      )}
    </div>
  );
}
