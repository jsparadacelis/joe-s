import type { Metadata } from "next";
import { PageHead } from "@/components/layout/PageHead";
import { NoticesView } from "@/components/notices/NoticesView";

export const metadata: Metadata = { title: "Avisos" };

export default function Page() {
  return (
    <>
      <PageHead title="Avisos" description="Pausas que ya superaron su fecha prevista de reanudación." />
      <NoticesView />
    </>
  );
}
