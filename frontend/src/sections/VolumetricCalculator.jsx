import { useMemo, useState } from "react";
import { Calculator, Ruler, Boxes, Weight, RotateCcw } from "lucide-react";

export default function VolumetricCalculator() {
  const [form, setForm] = useState({
    length: "",
    width: "",
    height: "",
    boxes: "1",
    actualWeight: "",
    divisor: "5000",
  });

  const result = useMemo(() => {
    const length = Number(form.length);
    const width = Number(form.width);
    const height = Number(form.height);
    const boxes = Number(form.boxes);
    const actual = Number(form.actualWeight);
    const divisor = Number(form.divisor);

    const validDimensions =
      length > 0 && width > 0 && height > 0 && boxes > 0 && divisor > 0;

    const volumetric = validDimensions
      ? (length * width * height * boxes) / divisor
      : 0;

    const actualWeight = Number.isFinite(actual) && actual > 0 ? actual : 0;

    return {
      validDimensions,
      volumetric,
      actual: actualWeight,
      chargeable: Math.max(volumetric, actualWeight),
    };
  }, [form]);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((previous) => ({ ...previous, [name]: value }));
  };

  const reset = () => {
    setForm({
      length: "",
      width: "",
      height: "",
      boxes: "1",
      actualWeight: "",
      divisor: "5000",
    });
  };

  return (
    <div className="volumetric-page">
      <div className="volumetric-heading">
        <span className="volumetric-eyebrow">SMARTLOGIX / WEIGHT MANAGEMENT</span>
        <h1>Volumetric Calculation</h1>
        <p>Calculate volumetric, actual and chargeable shipment weight.</p>
      </div>

      <section className="volumetric-card">
        <div className="volumetric-card-heading">
          <div className="volumetric-icon"><Calculator size={23} /></div>
          <div>
            <span>SHIPMENT WEIGHT TOOL</span>
            <h2>Package Dimensions</h2>
            <p>Enter dimensions in centimetres and weights in kilograms.</p>
          </div>
        </div>

        <div className="volumetric-grid">
          <label className="volumetric-field">
            <span><Ruler size={15} /> Length (cm)</span>
            <input name="length" type="number" min="0" step="0.01"
              placeholder="e.g. 100" value={form.length} onChange={handleChange} />
          </label>
          <label className="volumetric-field">
            <span><Ruler size={15} /> Width (cm)</span>
            <input name="width" type="number" min="0" step="0.01"
              placeholder="e.g. 80" value={form.width} onChange={handleChange} />
          </label>
          <label className="volumetric-field">
            <span><Ruler size={15} /> Height (cm)</span>
            <input name="height" type="number" min="0" step="0.01"
              placeholder="e.g. 60" value={form.height} onChange={handleChange} />
          </label>
          <label className="volumetric-field">
            <span><Boxes size={15} /> Number of Boxes</span>
            <input name="boxes" type="number" min="1" step="1"
              value={form.boxes} onChange={handleChange} />
          </label>
          <label className="volumetric-field">
            <span><Weight size={15} /> Actual Weight (kg)</span>
            <input name="actualWeight" type="number" min="0" step="0.01"
              placeholder="e.g. 75" value={form.actualWeight} onChange={handleChange} />
          </label>
          <label className="volumetric-field">
            <span>Volumetric Divisor</span>
            <select name="divisor" value={form.divisor} onChange={handleChange}>
              <option value="5000">5000 (common air-freight divisor)</option>
              <option value="6000">6000</option>
            </select>
          </label>
        </div>

        <div className="volumetric-results">
          <div className="volumetric-result">
            <small>VOLUMETRIC WEIGHT</small>
            <strong>{result.volumetric.toFixed(2)} kg</strong>
          </div>
          <div className="volumetric-result">
            <small>ACTUAL WEIGHT</small>
            <strong>{result.actual.toFixed(2)} kg</strong>
          </div>
          <div className="volumetric-result volumetric-chargeable">
            <small>CHARGEABLE WEIGHT</small>
            <strong>{result.chargeable.toFixed(2)} kg</strong>
          </div>
        </div>

        {!result.validDimensions && (
          <p className="volumetric-hint">
            Enter positive length, width, height and box count to calculate volumetric weight.
          </p>
        )}

        <p className="volumetric-formula">
          Formula: (Length Ã— Width Ã— Height Ã— Number of Boxes) Ã· Divisor.
          Chargeable weight is the higher of actual and volumetric weight.
          Confirm the divisor required by your carrier before booking.
        </p>

        <button type="button" className="volumetric-reset" onClick={reset}>
          <RotateCcw size={16} /> Reset Calculator
        </button>
      </section>
    </div>
  );
}


