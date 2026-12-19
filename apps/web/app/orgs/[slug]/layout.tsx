import { QueryProvider } from "@/components/query-provider";
import { StaffShell } from "@/components/staff-shell";

export default async function OrganizationLayout({ children, params }: { children: React.ReactNode; params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return (
    <QueryProvider>
      <StaffShell slug={slug}>{children}</StaffShell>
    </QueryProvider>
  );
}
