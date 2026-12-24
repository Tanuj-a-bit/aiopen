import type { Metadata } from "next";
import "./globals.css";
import { AppProvider } from "@/components/AppProvider";
import { Navbar } from "@/components/Navbar";
import { Footer } from "@/components/Footer";
import { GenieWidget } from "@/components/GenieWidget";

export const metadata: Metadata = {
  title: "Twiggy — Safe AI Food Ordering",
  description: "Order food across 6 Indian cities with Genie, your allergy-safe MCP food assistant.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans min-h-screen bg-white text-ink">
        <AppProvider>
          <Navbar />
          <main className="min-h-[calc(100vh-160px)]">{children}</main>
          <Footer />
          <GenieWidget />
        </AppProvider>
      </body>
    </html>
  );
}
