import type { Metadata } from "next";
import { StaffInvite } from "@/components/staff-invite";
import { staffInviteMessages } from "@/lib/messages";

export const metadata: Metadata = { title: `${staffInviteMessages.title} · SkillForge` };

export default function StaffInvitePage() {
  return <StaffInvite />;
}
