import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Meeting Minutes",
  description: "Upload meeting audio and generate speaker-based meeting minutes."
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
