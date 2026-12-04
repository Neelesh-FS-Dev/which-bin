import { render } from "@testing-library/react-native";

import { BinBadge } from "./BinBadge";

describe("BinBadge", () => {
  it("shows the bin label as text and as the accessible name, so colour is not the only cue", async () => {
    const { getByText, getByLabelText } = await render(<BinBadge category="recycling" label="Green recycling bin" icon="recycle" />);
    expect(getByText("Green recycling bin")).toBeOnTheScreen();
    expect(getByLabelText("Bin: Green recycling bin")).toBeOnTheScreen();
  });
});
