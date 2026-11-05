import type { Metadata } from "next";
import { IBM_Plex_Sans, IBM_Plex_Mono } from "next/font/google";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

const plexSans = IBM_Plex_Sans({ variable: "--font-plex-sans", weight: ["300", "400", "500", "600"], subsets: ["latin"] });
const plexMono = IBM_Plex_Mono({ variable: "--font-plex-mono", weight: ["400", "500"], subsets: ["latin"] });

const SITE_URL = "https://nimbotics.net";
const SITE_NAME = "Nimbotics";
const SHARE_TITLE = "Nimbotics · One robot learns it. Every robot remembers.";
const SHARE_DESCRIPTION =
  "Nimbotics discovers robot motion in simulation, stores simulation-verified experience in shared memory, and retargets each skill through another robot’s own kinematics.";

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
    <html lang="en" suppressHydrationWarning className={`${plexSans.variable} ${plexMono.variable} h-full antialiased`}>
      <body className="min-h-full font-sans">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
