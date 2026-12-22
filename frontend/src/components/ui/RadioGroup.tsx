import { useId } from "react";

import { describedBy, FieldMessages, type FieldProps } from "./Field";
import type { Option } from "./Select";

interface RadioGroupProps<V extends string> extends FieldProps {
  options: Option<V>[];
  value: V | undefined;
  onChange: (value: V) => void;
}

export function RadioGroup<V extends string>({
  label,
  hint,
  error,
  options,
  value,
  onChange,
}: RadioGroupProps<V>) {
  const id = useId();
  return (
    <fieldset aria-describedby={describedBy(id, { hint, error })}>
      <legend className="font-medium">{label}</legend>
      <div className="flex flex-wrap gap-x-6">
        {options.map((o) => (
          <label key={o.value} className="flex min-h-touch cursor-pointer items-center gap-2">
            <input
              type="radio"
              name={id}
              value={o.value}
              checked={value === o.value}
              onChange={() => onChange(o.value)}
              className="size-5 accent-brand"
            />
            <span>{o.label}</span>
          </label>
        ))}
      </div>
      <FieldMessages id={id} hint={hint} error={error} />
    </fieldset>
  );
}
