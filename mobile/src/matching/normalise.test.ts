import cases from "./__fixtures__/normalise-cases.json";
import { normalise, singularise } from "./normalise";

// Expected values were produced by backend/app/normalise.py. If these drift, offline and server answers disagree.
describe("normalise matches the backend", () => {
  it.each(cases.map((c) => [c.input, c.expected] as const))("%j -> %j", (input, expected) => {
    expect(normalise(input)).toBe(expected);
  });

  it("keeps words whose trailing s is not a plural", () => {
    expect(singularise("glass")).toBe("glass");
    expect(singularise("bus")).toBe("bus");
  });
});
