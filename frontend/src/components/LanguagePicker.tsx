export type CardLanguage = "hi" | "kn" | "en";

const options: { value: CardLanguage; label: string }[] = [
  { value: "hi", label: "Hindi" },
  { value: "kn", label: "Kannada" },
  { value: "en", label: "English" },
];

export function LanguagePicker({
  value,
  onChange,
  label = "Care-card language",
}: {
  value: CardLanguage;
  onChange: (value: CardLanguage) => void;
  label?: string;
}) {
  return (
    <div className="field">
      <label htmlFor="language-picker">{label}</label>
      <select
        id="language-picker"
        value={value}
        onChange={(event) => onChange(event.target.value as CardLanguage)}
      >
        {options.map((option) => (
          <option value={option.value} key={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
