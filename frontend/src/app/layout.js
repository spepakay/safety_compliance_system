import { Geist } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/context/AuthContext";

const geist = Geist({ subsets: ["latin"], variable: "--font-geist" });

export const metadata = {
  title: "Thinkprecise – Smart Surveillance Dashboard",
  description: "AI-powered video surveillance platform. Monitor, manage, and secure your spaces in real-time.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className={geist.variable}>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
