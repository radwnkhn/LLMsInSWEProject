import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";

import { NavBar } from "@/components/NavBar";

import "./globals.css";

const geistSans = Geist({ subsets: ["latin"], variable: "--font-geist-sans" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" });

export const metadata: Metadata = {
  title: "Alibi: feedback for your lifts",
  description: "Upload a set, get one fix and one cue, backed by measurements from your video.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#f7f7f4" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable}`}>
      <body className="antialiased">
        <NavBar />
        <main className="animate-fade-up mx-auto w-full max-w-xl px-4 pt-8 pb-16 sm:px-5">{children}</main>
      </body>
    </html>
  );
}
