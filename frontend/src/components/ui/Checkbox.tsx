import { useId, type InputHTMLAttributes } from "react";

import { describedBy, FieldMessages, type FieldProps } from "./Field";

type CheckboxProps = FieldProps & Omit<InputHTMLAttributes<HTMLInputElement>, "type">;

export function Checkbox({ label, hint, error, id, ...rest }: CheckboxProps) {
  const auto = useId();
  const fieldId = id ?? auto;
  return (
    <div>
      <label htmlFor={fieldId} className="flex min-h-touch cursor-pointer items-center gap-3">
        <input
          id={fieldId}
          type="checkbox"
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(fieldId, { hint, error })}
          className="size-5 shrink-0 accent-brand"
          {...rest}
        />
        <span>{label}</span>
      </label>
      <FieldMessages id={fieldId} hint={hint} error={error} />
    </div>
  );
}
