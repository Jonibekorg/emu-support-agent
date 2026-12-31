import type { Metadata } from "next";
import { Admin } from "@/components/admin";

export const metadata: Metadata = {
  title: "Admin – EMU Express support assistant (student project)",
  robots: { index: false },
};

export default function AdminPage() {
  return <Admin />;
}
