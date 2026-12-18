import { Suspense } from "react";
import { ConnectApp } from "@/components/connect/ConnectApp";
import { Loading } from "@/components/ui";

export const metadata = { title: "Connect the app · Nimbotics" };

export default function Page() {
  return <Suspense fallback={<Loading label="Loading…" />}><ConnectApp /></Suspense>;
}
