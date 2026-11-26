import type { Metadata } from "next";
import { IBM_Plex_Sans, IBM_Plex_Mono, Instrument_Sans } from "next/font/google";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

// Instrument Sans is the page font; Plex Sans stays for the wordmark, whose dot is placed by Plex's metrics (Logo.tsx).
const instrumentSans = Instrument_Sans({ variable: "--font-instrument-sans", subsets: ["latin"] });
const plexSans = IBM_Plex_Sans({ variable: "--font-plex-sans", weight: ["500", "600"], subsets: ["latin"] });
const plexMono = IBM_Plex_Mono({ variable: "--font-plex-mono", weight: ["400", "500"], subsets: ["latin"] });

const SITE_URL = "https://nimbotics.net";
const SITE_NAME = "Nimbotics";
const SHARE_TITLE = "Nimbotics · One robot learns it. Every robot keeps it.";
const SHARE_DESCRIPTION =
  "Pick a robot and describe a task. Nimbotics learns it in simulation on your Mac and saves what passes for the next robot.";

// The share image comes from the opengraph-image.png file beside this layout (scripts/og-image.mjs makes it).
export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: SHARE_TITLE,
  description: SHARE_DESCRIPTION,
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    title: SHARE_TITLE,
    description: SHARE_DESCRIPTION,
    url: "./",
  },
  twitter: {
    card: "summary_large_image",
    title: SHARE_TITLE,
    description: SHARE_DESCRIPTION,
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" suppressHydrationWarning className={`${instrumentSans.variable} ${plexSans.variable} ${plexMono.variable} h-full antialiased`}>
      <body className="min-h-full font-sans">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
