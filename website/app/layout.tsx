import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Forecast Studio",
  description: "Local MIS forecasting and business-plan review dashboard.",
  openGraph: {
    title: "Forecast Studio",
    description: "From MIS to a decision-ready financial plan.",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "Forecast Studio financial planning dashboard" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "Forecast Studio",
    description: "From MIS to a decision-ready financial plan.",
    images: ["/og.png"],
  },
  icons: {
    icon: "/favicon.svg",
    shortcut: "/favicon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
