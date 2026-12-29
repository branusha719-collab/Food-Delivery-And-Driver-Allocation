import React from 'react';
import { AREAS, OTHER_AREA } from '../lib/areas';

const AreaSelect = (props) => (
  <select {...props}>
    <option value="" disabled>Choose an area</option>
    {AREAS.map((area) => <option key={area.id} value={area.id}>{area.name}</option>)}
    <option value={OTHER_AREA}>Somewhere else in the city</option>
  </select>
);

export default AreaSelect;
