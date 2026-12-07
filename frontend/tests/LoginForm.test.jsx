import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../src/hooks/useAuth";
import LoginPage from "../src/pages/LoginPage";

describe("LoginPage", () => {
  it("renders accessible form labels and validates empty submission", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>
    );

    expect(screen.getByLabelText(/username/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /sign in/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/please enter both username and password/i);
  });

  it("fills demo credentials when demo button is clicked", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>
    );

    await user.click(screen.getByRole("button", { name: "Admin" }));
    expect(screen.getByLabelText(/username/i)).toHaveValue("admin");
    expect(screen.getByLabelText(/password/i)).toHaveValue("Admin@MediBridge2026");
  });
});
