import React, { useState } from 'react';
import { MapPin, Plus, PencilSimple, Trash, House, Briefcase, MapTrifold, CheckCircle } from '@phosphor-icons/react';
import AreaSelect from '../components/AreaSelect';
import { pickAddress, saveAddresses, useAddresses } from '../lib/addresses';
import { areaName } from '../lib/areas';
import { features } from '../services/api';
import { useAuth } from '../context/AuthContext';
import './ProfilePages.css';

const EMPTY = { type: 'home', label: '', address: '', area: '', city: '', zip: '' };

const AddressBook = () => {
  const { addresses } = useAddresses();
  const setAddresses = (update) => saveAddresses(update(addresses));

  const [showAddForm, setShowAddForm] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [formData, setFormData] = useState(EMPTY);

  const setDefault = (id) => {
    setAddresses(prev => prev.map(a => ({ ...a, isDefault: a.id === id })));
    pickAddress(id);
  };

  const removeAddress = (id) => {
    setAddresses(prev => {
      const rest = prev.filter(a => a.id !== id);
      return rest.map((a, i) => (rest.some(r => r.isDefault) ? a : { ...a, isDefault: i === 0 }));
    });
    if (editingId === id) cancelForm();
  };

  const startEdit = (addr) => {
    setEditingId(addr.id);
    setFormData({ type: addr.type, label: addr.label, address: addr.address, area: addr.area || '', city: addr.city, zip: addr.zip });
    setShowAddForm(true);
  };

  const saveAddress = (event) => {
    event.preventDefault();
    const { type } = formData;
    const fields = { ...formData, label: formData.label.trim() || type[0].toUpperCase() + type.slice(1) };
    if (editingId) {
      setAddresses(prev => prev.map(a => a.id === editingId ? { ...a, ...fields } : a));
    } else {
      setAddresses(prev => [...prev, { id: Date.now(), ...fields, isDefault: prev.length === 0 }]);
    }
    setShowAddForm(false);
    setEditingId(null);
    setFormData(EMPTY);
  };

  const cancelForm = () => {
    setShowAddForm(false);
    setEditingId(null);
    setFormData(EMPTY);
  };

  const getIcon = (type) => {
    if (type === 'home') return <House size={22} weight="duotone" />;
    if (type === 'work') return <Briefcase size={22} weight="duotone" />;
    return <MapTrifold size={22} weight="duotone" />;
  };

  return (
    <div className="profile-page">
      <div className="profile-page-header">
        <h1>Saved addresses</h1>
        <p className="subtitle">Manage your delivery addresses</p>
      </div>

      <div className="addresses-list">
        {addresses.map(addr => (
          <div key={addr.id} className={`address-card ${addr.isDefault ? 'default' : ''}`}>
            <div className="address-icon">{getIcon(addr.type)}</div>
            <div className="address-details">
              <div className="address-label-row">
                <span className="address-type-label">{addr.label}</span>
                {addr.isDefault && <span className="address-default-tag"><CheckCircle size={14} weight="fill" /> Default</span>}
              </div>
              <span className="address-full">{addr.address}</span>
              <span className="address-city">{areaName(addr.area) && `${areaName(addr.area)}, `}{addr.city}, {addr.zip}</span>
            </div>
            <div className="address-actions">
              {!addr.isDefault && (
                <button className="btn-set-default" onClick={() => setDefault(addr.id)}>Set as default</button>
              )}
              <button className="btn-edit-addr" aria-label={`Edit ${addr.label}`} onClick={() => startEdit(addr)}><PencilSimple size={16} /></button>
              <button className="btn-remove-addr" aria-label={`Remove ${addr.label}`} onClick={() => removeAddress(addr.id)}><Trash size={16} /></button>
            </div>
          </div>
        ))}
      </div>

      {!showAddForm ? (
        <button className="btn-add-address" onClick={() => { setEditingId(null); setFormData(EMPTY); setShowAddForm(true); }}>
          <Plus size={18} /> Add an address
        </button>
      ) : (
        <form className="address-card-form" onSubmit={saveAddress}>
          <h3>{editingId ? 'Edit address' : 'Add an address'}</h3>
          <div className="address-type-picker">
            {['home', 'work', 'other'].map(t => (
              <button type="button" key={t} aria-pressed={formData.type === t} className={`type-btn ${formData.type === t ? 'active' : ''}`} onClick={() => setFormData({ ...formData, type: t })}>
                {t === 'home' && <House size={16} />}
                {t === 'work' && <Briefcase size={16} />}
                {t === 'other' && <MapTrifold size={16} />}
                {t.charAt(0).toUpperCase() + t.slice(1)}
              </button>
            ))}
          </div>
          <div className="form-grid">
            <div className="form-field full-width">
              <label htmlFor="addr-label">Label (optional)</label>
              <input id="addr-label" maxLength={40} type="text" placeholder="e.g. Mom's House" value={formData.label} onChange={e => setFormData({ ...formData, label: e.target.value })} />
            </div>
            <div className="form-field full-width">
              <label htmlFor="addr-address">Full address</label>
              <input id="addr-address" maxLength={200} pattern=".*\S.*" title="Enter your address" type="text" placeholder="Flat, building and street" required minLength={5} value={formData.address} onChange={e => setFormData({ ...formData, address: e.target.value })} />
            </div>
            {features.areas && (
              <div className="form-field full-width">
                <label htmlFor="address-area">Area</label>
                <AreaSelect id="address-area" required value={formData.area} onChange={e => setFormData({ ...formData, area: e.target.value })} />
              </div>
            )}
            <div className="form-field">
              <label htmlFor="addr-city">City</label>
              <input id="addr-city" maxLength={60} pattern=".*\S.*" title="Enter your city" type="text" placeholder="City" required value={formData.city} onChange={e => setFormData({ ...formData, city: e.target.value })} />
            </div>
            <div className="form-field">
              <label htmlFor="addr-zip">PIN code</label>
              <input id="addr-zip" inputMode="numeric" pattern="[0-9 ]{4,8}" title="Numbers only" type="text" placeholder="PIN code" required value={formData.zip} onChange={e => setFormData({ ...formData, zip: e.target.value })} />
            </div>
          </div>
          <div className="form-actions">
            <button type="submit" className="btn-primary">Save address</button>
            <button type="button" className="btn-quiet" onClick={cancelForm}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
};

const Addresses = () => {
  const { user, openSignIn } = useAuth();
  if (user) return <AddressBook key={user.id} />;
  return (
    <div className="profile-page">
      <div className="profile-page-header">
        <h1>Saved addresses</h1>
        <p className="subtitle">Sign in to see, add or change your delivery addresses.</p>
      </div>
      <button className="btn-primary" onClick={openSignIn}>Sign in</button>
    </div>
  );
};

export default Addresses;
