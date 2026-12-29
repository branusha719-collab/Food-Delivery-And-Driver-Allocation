import React from 'react';
import { MapPin, WarningCircle } from '@phosphor-icons/react';
import { AREAS } from '../lib/areas';

/** Shows where the driver is taken to be, and lets them choose an area instead of the device. */
const DriverLocation = ({ area, status, onChoose }) => (
  <section className="driver-place">
    <label className="field">
      Where you are
      <select value={area} onChange={(e) => onChoose(e.target.value)}>
        <option value="">Use this device's location</option>
        {AREAS.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
      </select>
    </label>
    <p role="status" className={status?.isError ? 'notice notice-error' : 'driver-place-note'}>
      {status?.isError ? <WarningCircle size={20} weight="fill" /> : <MapPin size={18} weight="fill" />}
      <span>{status?.text || 'Shared only while you’re online, to send you nearby orders.'}</span>
    </p>
  </section>
);

export default DriverLocation;
