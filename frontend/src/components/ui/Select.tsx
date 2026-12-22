import { clsx } from "clsx";
import { useId, type SelectHTMLAttributes } from "react";

import { controlClass, describedBy, FieldShell, type FieldProps } from "./Field";

export interface Option<V extends string = string> {
  value: V;
  label: string;
}

type SelectProps = FieldProps & { options: Option[] } & SelectHTMLAttributes<HTMLSelectElement>;

export function Select({ label, hint, error, options, className, id, ...rest }: SelectProps) {
  const auto = useId();
  const fieldId = id ?? auto;
  return (
    <FieldShell id={fieldId} label={label} hint={hint} error={error}>
      <select
        id={fieldId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(fieldId, { hint, error })}
        className={clsx(controlClass, className)}
        {...rest}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </FieldShell>
  );
}
