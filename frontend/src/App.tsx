import { Route, Routes } from "react-router";

import { AppShell } from "./app/AppShell";
import { RequireAuth, RequireRole } from "./auth/guards";
import { AdminPage } from "./pages/AdminPage";
import { ConflictsPage } from "./pages/ConflictsPage";
import { DiagnosticsPage } from "./pages/DiagnosticsPage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { MorePage } from "./pages/MorePage";
import { NoteEditPage } from "./pages/NoteEditPage";
import { NotesPage } from "./pages/NotesPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { NotFoundPage, PlaceholderPage } from "./pages/PlaceholderPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RecordsPage } from "./pages/RecordsPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { ReviewItemPage } from "./pages/review/ReviewItemPage";
import { ReviewProgressPage } from "./pages/review/ReviewProgressPage";
import { ReviewQueuePage } from "./pages/review/ReviewQueuePage";
import { SettingsPage } from "./pages/SettingsPage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<HomePage />} />
        <Route path="login" element={<LoginPage />} />
        <Route path="register" element={<RegisterPage />} />
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
        <Route path="assistant" element={<PlaceholderPage nameKey="nav.assistant" />} />
        <Route path="appointments" element={<PlaceholderPage nameKey="nav.appointments" />} />
        <Route path="more" element={<MorePage />} />
        <Route element={<RequireAuth />}>
          <Route path="onboarding" element={<OnboardingPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="records" element={<RecordsPage />} />
          <Route path="records/notes" element={<NotesPage />} />
          <Route path="records/notes/new" element={<NoteEditPage />} />
          <Route path="records/notes/:id" element={<NoteEditPage />} />
          <Route path="conflicts" element={<ConflictsPage />} />
          <Route path="more/sync" element={<DiagnosticsPage />} />
          <Route element={<RequireRole roles={["admin", "reviewer"]} />}>
            <Route path="admin" element={<AdminPage />} />
            <Route path="admin/review" element={<ReviewQueuePage />} />
            <Route path="admin/review/progress" element={<ReviewProgressPage />} />
            <Route path="admin/review/items/:id" element={<ReviewItemPage />} />
          </Route>
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
