import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { NavBar } from "@/components/NavBar";
import { ApiError, api } from "@/lib/api";
import { clearSession, setSession } from "@/lib/session";

const navigation = vi.hoisted(() => ({ push: vi.fn(), pathname: "/upload" }));
vi.mock("next/navigation", () => ({ useRouter: () => navigation, usePathname: () => navigation.pathname }));
vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api")>();
  return { ...original, api: { ...original.api, me: vi.fn(), logout: vi.fn() } };
});

const user = { id: "u1", email: "lifter@virginia.edu", is_admin: false, is_trainer: false };

beforeEach(() => { vi.resetAllMocks(); navigation.pathname = "/upload"; });
afterEach(() => clearSession());

describe("US-29 admin and trainer navigation", () => {
  it("us29_admin_sees_an_admin_link_to_the_dashboard", async () => {
    setSession("admin-token");
    vi.mocked(api.me).mockResolvedValue({ ...user, is_admin: true });
    render(<NavBar />);
    expect(await screen.findByRole("link", { name: "Admin" })).toHaveAttribute("href", "/admin");
    expect(api.me).toHaveBeenCalledWith("admin-token");
  });

  it("us29_trainer_sees_a_grading_link", async () => {
    setSession("trainer-token");
    vi.mocked(api.me).mockResolvedValue({ ...user, is_trainer: true });
    render(<NavBar />);
    expect(await screen.findByRole("link", { name: "Grading" })).toHaveAttribute("href", "/grading");
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();
  });

  it("us29_regular_lifter_sees_no_admin_or_grading_link", async () => {
    setSession("lifter-token");
    vi.mocked(api.me).mockResolvedValue(user);
    render(<NavBar />);
    await waitFor(() => expect(api.me).toHaveBeenCalled());
    expect(screen.getByRole("link", { name: "History" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Grading" })).not.toBeInTheDocument();
  });

  it("us29_role_lookup_failure_keeps_the_normal_links", async () => {
    setSession("expired-token");
    vi.mocked(api.me).mockRejectedValue(new ApiError(401, "Not signed in"));
    render(<NavBar />);
    await waitFor(() => expect(api.me).toHaveBeenCalled());
    expect(screen.getByRole("link", { name: "Upload" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();
  });

  it("us29_logged_out_does_not_look_up_a_role", () => {
    render(<NavBar />);
    expect(api.me).not.toHaveBeenCalled();
    expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument();
  });

  it("us29_admin_link_is_marked_current_on_admin_pages", async () => {
    navigation.pathname = "/admin/faults";
    setSession("admin-token");
    vi.mocked(api.me).mockResolvedValue({ ...user, is_admin: true });
    render(<NavBar />);
    expect(await screen.findByRole("link", { name: "Admin" })).toHaveAttribute("aria-current", "page");
  });
});
