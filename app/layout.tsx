import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { InteractionSounds } from "@/components/site/InteractionSounds";
import { ThemeSync } from "@/components/site/ThemeSync";
import { cn } from "@/lib/utils";

/* Beautiful UI fonts (slev12397/beautiful-ui app/layout.tsx):
 * Inter -> --font-inter, JetBrains Mono -> --font-mono-face.
 * globals.css maps --font-sans/--font-mono onto these variables. */
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono-face",
});

export const metadata: Metadata = {
  title: "Browser Agent",
  description: "BrowserShield agent frontend",
};

/* Upstream pre-paint theme script: dark by default, light only if the
 * visitor previously chose light (localStorage "bui-theme"). ThemeSync
 * below re-applies it after hydration (React reconciles <html> class). */
const themeScript = `(function(){try{var t=localStorage.getItem("bui-theme");document.documentElement.classList.toggle("dark",t!=="light")}catch(e){document.documentElement.classList.add("dark")}})()`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={cn(
        "h-full",
        "antialiased",
        inter.variable,
        mono.variable,
        "font-sans",
      )}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-full flex flex-col">
        <ThemeSync />
        <InteractionSounds />
        {children}
      </body>
    </html>
  );
}
