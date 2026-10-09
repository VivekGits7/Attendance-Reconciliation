import { useState } from "react";
import { authApi } from "@/components/auth/Authapi";
import { settingsApi } from "@/components/settings/Settingsapi";
import { Button } from "@/components/ui/button";
import {
  Badge,
  Card,
  ErrorNotice,
  Field,
  Input,
  Loading,
  PageTitle,
} from "@/components/ui/primitives";
import { RecordDetails } from "@/components/ui/data";
import { useResource } from "@/hooks/useResource";
import { useAppDispatch } from "@/redux/hooks";
import { profileUpdated } from "@/redux/authSlice";
import { apiUrl, errorMessage } from "@/redux/axios";
import { showToast } from "@/utils/toast";
import type { User } from "@/types/contracts";

export default function Settings() {
  const profile = useResource((signal) => authApi.profile(signal), "profile");
  const info = useResource((signal) => settingsApi.info(signal), "info");
  const health = useResource((signal) => settingsApi.health(signal), "health");
  return (
    <>
      <PageTitle
        title="Profile & service"
        description="Update your admin profile and check the attendance service connection."
      />
      <Card title="Your profile">
        {profile.loading ? (
          <Loading />
        ) : profile.error ? (
          <ErrorNotice error={profile.error} retry={profile.refresh} />
        ) : (
          profile.data && (
            <ProfileForm
              key={profile.data.data.updated_at}
              user={profile.data.data}
              onSaved={profile.refresh}
            />
          )
        )}
      </Card>
      <div className="grid gap-6 md:grid-cols-2">
        <Card title="Attendance service">
          {info.loading ? (
            <Loading />
          ) : info.error ? (
            <ErrorNotice error={info.error} retry={info.refresh} />
          ) : (
            info.data && <RecordDetails value={info.data.data} />
          )}
          <p className="mt-4 break-all text-xs text-muted-foreground">
            Service URL: {apiUrl || window.location.origin}
          </p>
        </Card>
        <Card title="Database connection">
          {health.loading ? (
            <Loading />
          ) : health.error ? (
            <ErrorNotice error={health.error} retry={health.refresh} />
          ) : (
            health.data && (
              <>
                <Badge tone="good">Service responding</Badge>
                <div className="mt-4">
                  <RecordDetails value={health.data.data} />
                </div>
              </>
            )
          )}
          <Button
            variant="secondary"
            className="mt-4"
            disabled={health.loading}
            onClick={health.refresh}
          >
            Check connection
          </Button>
        </Card>
      </div>
    </>
  );
}
function ProfileForm({ user, onSaved }: { user: User; onSaved: () => void }) {
  const dispatch = useAppDispatch();
  const [name, setName] = useState(user.full_name);
  const [phone, setPhone] = useState(user.phone ?? "");
  const [avatar, setAvatar] = useState(user.avatar_url ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <div className="space-y-6">
      <form
        className="space-y-5"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError("");
          try {
            const response = await authApi.updateProfile({
              full_name: name.trim(),
              phone: phone.trim() || null,
              avatar_url: avatar.trim() || null,
            });
            dispatch(profileUpdated(response.data));
            showToast(response.message);
            onSaved();
          } catch (reason) {
            setError(errorMessage(reason));
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name">
            <Input
              required
              minLength={2}
              maxLength={120}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Field
            label="Phone"
            hint="Optional. Clear the field to remove your number."
          >
            <Input
              type="tel"
              minLength={7}
              maxLength={20}
              pattern="\+?[0-9 \-]+"
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
            />
          </Field>
          <Field label="Email">
            <Input value={user.email} disabled />
          </Field>
          <Field
            label="Avatar URL"
            hint="Optional. Paste a URL or upload an avatar below."
          >
            <Input
              maxLength={1000}
              value={avatar}
              onChange={(event) => setAvatar(event.target.value)}
            />
          </Field>
        </div>
        {error && <ErrorNotice error={error} />}
        <Button type="submit" busy={busy}>
          Save profile
        </Button>
      </form>
      <details>
        <summary className="min-h-11 cursor-pointer text-sm font-medium">
          Account details
        </summary>
        <RecordDetails value={user} />
      </details>
    </div>
  );
}
