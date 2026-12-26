import AuthCard from "@/components/auth-card";

// The "Forgot password?" link on the login page. There is no self-service reset: an administrator
// makes a one-time link (Admin, Users) that opens /reset-password.
export default function ForgotPasswordPage() {
  return (
    <AuthCard
      title="Reset your password"
      subtitle="Ask your administrator for a reset link."
      switchPrompt="Remembered it?"
      switchLabel="Back to log in"
      switchHref="/login"
      art="memory"
    >
      <p className="text-base leading-6 text-ink-muted">
        Your administrator can make a link that lets you set a new password. It works once, for one hour.
      </p>
    </AuthCard>
  );
}
