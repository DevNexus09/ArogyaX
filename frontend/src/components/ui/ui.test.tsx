import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../../i18n";
import bn from "../../i18n/bn.json";
import en from "../../i18n/en.json";
import {
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  Dialog,
  EmptyState,
  RadioGroup,
  Select,
  Spinner,
  StatusChip,
  TextArea,
  TextField,
  ToastProvider,
  useToast,
} from ".";

beforeEach(async () => {
  await i18n.changeLanguage("en");
});

describe("Button", () => {
  it("is a plain button by default and clicks", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Save</Button>);
    const button = screen.getByRole("button", { name: "Save" });
    expect(button).toHaveAttribute("type", "button");
    await userEvent.click(button);
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("is disabled and busy while loading, and keeps its name", async () => {
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        Save
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Save" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    await userEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe("TextField / TextArea", () => {
  it("ties label, hint and error to the input", () => {
    render(<TextField label="Phone" hint="01…" error="Not valid" />);
    const input = screen.getByRole("textbox", { name: "Phone" });
    expect(input).toBeInvalid();
    expect(input).toHaveAccessibleDescription("01… Not valid");
    expect(screen.getByRole("alert")).toHaveTextContent("Not valid");
  });

  it("is valid without an error", () => {
    render(<TextArea label="Note" />);
    expect(screen.getByRole("textbox", { name: "Note" })).toBeValid();
  });
});

describe("Select", () => {
  it("is a labelled combobox with its options", async () => {
    render(
      <Select
        label="Sex"
        options={[
          { value: "f", label: "Female" },
          { value: "m", label: "Male" },
        ]}
      />,
    );
    const select = screen.getByRole("combobox", { name: "Sex" });
    await userEvent.selectOptions(select, "Male");
    expect(select).toHaveValue("m");
  });
});

describe("Checkbox", () => {
  it("toggles from its label and exposes the hint", async () => {
    render(<Checkbox label="Agree" hint="You can change this" />);
    const box = screen.getByRole("checkbox", { name: "Agree" });
    await userEvent.click(screen.getByText("Agree"));
    expect(box).toBeChecked();
    expect(box).toHaveAccessibleDescription("You can change this");
  });
});

describe("RadioGroup", () => {
  it("is a named group and reports the choice", async () => {
    const onChange = vi.fn();
    render(
      <RadioGroup
        label="Language"
        value="bn"
        onChange={onChange}
        options={[
          { value: "bn", label: "Bangla" },
          { value: "en", label: "English" },
        ]}
      />,
    );
    const group = screen.getByRole("group", { name: "Language" });
    expect(within(group).getByRole("radio", { name: "Bangla" })).toBeChecked();
    await userEvent.click(within(group).getByRole("radio", { name: "English" }));
    expect(onChange).toHaveBeenCalledWith("en");
  });
});

describe("Card, Badge, EmptyState, Spinner, Alert", () => {
  it("names a titled card as a region", () => {
    render(<Card title="My notes">body</Card>);
    expect(screen.getByRole("region", { name: "My notes" })).toHaveTextContent("body");
    expect(screen.getByRole("heading", { level: 2, name: "My notes" })).toBeInTheDocument();
  });

  it("renders badge and empty state content", () => {
    render(
      <>
        <Badge tone="info">3</Badge>
        <EmptyState title="Nothing here" description="Add one" action={<Button>Add</Button>} />
      </>,
    );
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("Nothing here")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add" })).toBeInTheDocument();
  });

  it("announces a labelled spinner and an error alert", () => {
    render(
      <>
        <Spinner label="Loading" />
        <Alert>Broken</Alert>
      </>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
    expect(screen.getByRole("alert")).toHaveTextContent("Broken");
  });
});

describe("Dialog", () => {
  function Demo() {
    const [open, setOpen] = useState(false);
    return (
      <>
        <Button onClick={() => setOpen(true)}>Open</Button>
        <Dialog
          open={open}
          title="Sure?"
          onClose={() => setOpen(false)}
          footer={
            <>
              <Button>No</Button>
              <Button>Yes</Button>
            </>
          }
        >
          Text
        </Dialog>
      </>
    );
  }

  it("traps focus, closes on Esc and restores focus", async () => {
    render(<Demo />);
    const opener = screen.getByRole("button", { name: "Open" });
    await userEvent.click(opener);
    const dialog = screen.getByRole("dialog", { name: "Sure?" });
    expect(dialog).toHaveFocus();
    await userEvent.tab();
    expect(screen.getByRole("button", { name: "No" })).toHaveFocus();
    await userEvent.tab();
    await userEvent.tab(); // past the last one: wraps
    expect(screen.getByRole("button", { name: "No" })).toHaveFocus();
    await userEvent.tab({ shift: true });
    expect(screen.getByRole("button", { name: "Yes" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });
});

describe("Toast", () => {
  function Trigger({ onAction }: { onAction: () => void }) {
    const { notify } = useToast();
    return (
      <Button
        onClick={() =>
          notify("Saved", { sticky: true, action: { label: "Undo", onClick: onAction } })
        }
      >
        Go
      </Button>
    );
  }

  it("announces politely, runs its action and goes away", async () => {
    const onAction = vi.fn();
    render(
      <ToastProvider>
        <Trigger onAction={onAction} />
      </ToastProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    expect(screen.getByText("Saved").closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(onAction).toHaveBeenCalledOnce();
    expect(screen.queryByText("Saved")).not.toBeInTheDocument();
  });
});

describe("StatusChip", () => {
  it.each(["local", "pending", "synced", "failed"] as const)(
    "labels %s in bn and en",
    async (k) => {
      render(<StatusChip kind={k} />);
      expect(screen.getByText(en.sync.status[k])).toBeInTheDocument();
      await i18n.changeLanguage("bn");
      expect(await screen.findByText(bn.sync.status[k])).toBeInTheDocument();
    },
  );
});
