import { TextField } from "@/components/ui/TextField";

import { FIELDS } from "./settingsRules";
import type { Errors, FieldName, Values } from "./settingsRules";

interface SettingInputsProps {
  values: Values;
  errors: Errors;
  onChange: (name: FieldName, value: string) => void;
}

export function SettingInputs({ values, errors, onChange }: SettingInputsProps) {
  return FIELDS.map(({ name, label, step }) => (
    <TextField
      key={name}
      label={label}
      type="number"
      inputMode="decimal"
      step={step}
      value={values[name]}
      error={errors[name]}
      onChange={(event) => {
        onChange(name, event.target.value);
      }}
    />
  ));
}
