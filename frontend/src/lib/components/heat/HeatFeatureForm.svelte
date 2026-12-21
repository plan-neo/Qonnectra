<script lang="ts">
	import type { HeatKind, HeatRecord } from '$lib/remote/heat/heat-data';

	import { m } from '$lib/paraglide/messages';

	import AttributeList from '$lib/components/AttributeList.svelte';
	import MessageBox from '$lib/components/MessageBox.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { getStatusOptions } from '$lib/remote/conduit/attribute-options.remote';
	import {
		formatPower,
		heatLabel,
		levelLabel,
		mediumLabel,
		stationTypeLabel
	} from '$lib/remote/heat/heat-data';
	import {
		deleteHeatFeature,
		getHeatFeature,
		getHeatLookups,
		updateHeatFeature
	} from '$lib/remote/heat/heat.remote';
	import { remoteErrorMessage } from '$lib/remote/shared/remote-error';

	let {
		kind,
		uuid,
		ontitle = () => {},
		onsaved = () => {},
		ondeleted = () => {},
		oneditgeometry,
		readonly = false,
		editHref
	}: {
		kind: HeatKind;
		uuid: string;
		/** Called with the feature's display name, for the drawer header. */
		ontitle?: (title: string) => void;
		/** Called after a save. */
		onsaved?: (record: HeatRecord) => void;
		/** Called after a delete. */
		ondeleted?: () => void;
		/** Shows a "move / reshape" button when given (planning only). */
		oneditgeometry?: () => void;
		/** Show the attributes without editing (map, outage and load pages). */
		readonly?: boolean;
		/** In read-only mode: link to edit the feature in the planning tab. */
		editHref?: string;
	} = $props();

	// svelte-ignore state_referenced_locally
	const [record, lookups, statuses] = await Promise.all([
		getHeatFeature({ kind, uuid }),
		getHeatLookups(),
		getStatusOptions()
	]);

	// svelte-ignore state_referenced_locally
	ontitle(heatLabel(kind, record));

	const str = (value: unknown) => (value === null || value === undefined ? '' : String(value));

	let name = $state(record.name ?? '');
	let status = $state(str(record.status));
	let year = $state(str(record.year));
	let comment = $state(record.comment ?? '');
	let diameter = $state(str(record.diameter_dn));
	let level = $state(record.level ?? 'distribution');
	let medium = $state(record.medium ?? 'pair');
	let pipeSystem = $state(str(record.pipe_system));
	let insulation = $state(str(record.insulation_series));
	let supplyTemp = $state(str(record.supply_temperature));
	let returnTemp = $state(str(record.return_temperature));
	let pressure = $state(str(record.pressure_stage));
	let fittingType = $state(str(record.fitting_type));
	let normallyOpen = $state(record.normally_open ?? true);
	let structureType = $state(str(record.structure_type));
	let capacity = $state(str(record.capacity_kw));
	let volume = $state(str(record.volume_m3));
	let stationType = $state(record.station_type ?? 'indirect');
	let load = $state(str(record.connected_load_kw));
	let meterNumber = $state(record.meter_number ?? '');

	let confirmBox = $state<ReturnType<typeof MessageBox> | null>(null);
	let saving = $state(false);

	/** Empty input as null, else the number. */
	function num(value: string): number | null {
		return value.trim() === '' ? null : Number(value);
	}

	/** The changed attributes for the backend. */
	function fields(): Record<string, string | number | boolean | null> {
		const common = {
			name: name.trim() || null,
			status: num(status),
			year: num(year),
			comment: comment.trim() || null
		};
		switch (kind) {
			case 'pipe':
				return {
					...common,
					level,
					medium,
					pipe_system: num(pipeSystem),
					diameter_dn: num(diameter),
					insulation_series: num(insulation),
					supply_temperature: num(supplyTemp),
					return_temperature: num(returnTemp),
					pressure_stage: num(pressure)
				};
			case 'fitting':
				return {
					...common,
					fitting_type: Number(fittingType),
					diameter_dn: num(diameter),
					normally_open: normallyOpen
				};
			case 'structure':
				return {
					...common,
					structure_type: Number(structureType),
					capacity_kw: num(capacity),
					volume_m3: num(volume)
				};
			case 'substation':
				return {
					...common,
					station_type: stationType,
					connected_load_kw: num(load),
					meter_number: meterNumber.trim() || null
				};
		}
	}

	/** The attributes as label/value rows for the read view. */
	function readRows(): { label: string; value: string | number | null | undefined }[] {
		const dn = record.diameter_dn != null ? `DN ${record.diameter_dn}` : null;
		const rows: { label: string; value: string | number | null | undefined }[] = [
			{ label: m.common_name(), value: record.name }
		];
		switch (kind) {
			case 'pipe':
				rows.push(
					{ label: m.heat_field_level(), value: levelLabel(record.level) },
					{ label: m.heat_field_medium(), value: mediumLabel(record.medium) },
					{ label: m.heat_field_pipe_system(), value: record.pipe_system_name },
					{ label: m.water_field_diameter(), value: dn },
					{ label: m.heat_field_insulation(), value: record.insulation_series },
					{
						label: m.heat_field_temperatures(),
						value:
							record.supply_temperature != null || record.return_temperature != null
								? `${record.supply_temperature ?? '–'} / ${record.return_temperature ?? '–'} °C`
								: null
					},
					{
						label: m.heat_field_pressure(),
						value: record.pressure_stage != null ? `PN ${record.pressure_stage}` : null
					},
					{ label: m.water_field_length(), value: `${(record.length ?? 0).toFixed(1)} m` }
				);
				break;
			case 'fitting':
				rows.push(
					{ label: m.water_field_fitting_type(), value: record.fitting_type_name },
					{
						label: m.water_field_normally_open(),
						value: record.normally_open === false ? m.common_no() : m.common_yes()
					},
					{ label: m.water_field_diameter(), value: dn }
				);
				break;
			case 'structure':
				rows.push(
					{ label: m.water_field_structure_type(), value: record.structure_type_name },
					{ label: m.heat_field_capacity(), value: formatPower(record.capacity_kw) },
					{
						label: m.heat_field_volume(),
						value: record.volume_m3 != null ? `${record.volume_m3} m³` : null
					}
				);
				break;
			case 'substation':
				rows.push(
					{ label: m.nav_address(), value: record.address_label },
					{ label: m.heat_field_station_type(), value: stationTypeLabel(record.station_type) },
					{ label: m.heat_field_load(), value: formatPower(record.connected_load_kw) },
					{ label: m.heat_field_meter(), value: record.meter_number }
				);
				break;
		}
		rows.push(
			{
				label: m.form_status(),
				value:
					statuses.find((option) => String(option.value) === String(record.status))?.label ??
					record.status_name
			},
			{ label: m.water_field_year(), value: record.year },
			{ label: m.water_field_comment(), value: record.comment }
		);
		return rows;
	}

	/** Saves the attributes. */
	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		try {
			const updated = await updateHeatFeature({ kind, uuid, fields: fields() });
			ontitle(heatLabel(kind, updated));
			onsaved(updated);
			globalToaster.success({ title: m.title_success(), description: m.message_water_saved() });
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_water_save_failed()
			});
		} finally {
			saving = false;
		}
	}

	/** Deletes the feature after confirmation. */
	async function remove() {
		try {
			await deleteHeatFeature({ kind, uuid });
			globalToaster.success({ title: m.title_success(), description: m.message_water_deleted() });
			ondeleted();
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_water_delete_failed()
			});
		}
	}
</script>

{#if readonly}
	<AttributeList rows={readRows()} />
{:else}
	<form id="heat-form" class="mr-4" onsubmit={save}>
		<fieldset class="flex flex-col gap-4">
			<label class="label">
				<span class="text-sm">{m.common_name()}</span>
				<input type="text" class="input" bind:value={name} />
			</label>

			{#if kind === 'pipe'}
				<label class="label">
					<span class="text-sm">{m.heat_field_level()}</span>
					<select class="select" bind:value={level}>
						{#each lookups.levels as option (option.id)}
							<option value={String(option.id)}>{levelLabel(String(option.id))}</option>
						{/each}
					</select>
				</label>
				<label class="label">
					<span class="text-sm">{m.heat_field_medium()}</span>
					<select class="select" bind:value={medium}>
						{#each lookups.media as option (option.id)}
							<option value={String(option.id)}>{mediumLabel(String(option.id))}</option>
						{/each}
					</select>
				</label>
				<label class="label">
					<span class="text-sm">{m.heat_field_pipe_system()}</span>
					<select class="select" bind:value={pipeSystem}>
						<option value="">–</option>
						{#each lookups.pipe_systems as option (option.id)}
							<option value={String(option.id)}>{option.label}</option>
						{/each}
					</select>
				</label>
				<div class="grid grid-cols-2 gap-3">
					<label class="label">
						<span class="text-sm">{m.water_field_diameter()}</span>
						<input type="number" class="input" min="0" step="1" bind:value={diameter} />
					</label>
					<label class="label">
						<span class="text-sm">{m.heat_field_insulation()}</span>
						<select class="select" bind:value={insulation}>
							<option value="">–</option>
							<option value="1">1</option>
							<option value="2">2</option>
							<option value="3">3</option>
						</select>
					</label>
					<label class="label">
						<span class="text-sm">{m.heat_field_supply_temperature()}</span>
						<input type="number" class="input" step="1" bind:value={supplyTemp} />
					</label>
					<label class="label">
						<span class="text-sm">{m.heat_field_return_temperature()}</span>
						<input type="number" class="input" step="1" bind:value={returnTemp} />
					</label>
				</div>
				<label class="label">
					<span class="text-sm">{m.heat_field_pressure()}</span>
					<input type="number" class="input" min="0" step="1" bind:value={pressure} />
				</label>
				<div class="label">
					<span class="text-sm">{m.water_field_length()}</span>
					<p class="text-sm">{(record.length ?? 0).toFixed(1)} m</p>
				</div>
			{:else if kind === 'fitting'}
				<label class="label">
					<span class="text-sm">{m.water_field_fitting_type()}</span>
					<select class="select" bind:value={fittingType} required>
						{#each lookups.fitting_types as option (option.id)}
							<option value={String(option.id)}>{option.label}</option>
						{/each}
					</select>
				</label>
				<label class="flex items-center gap-2">
					<input type="checkbox" class="checkbox" bind:checked={normallyOpen} />
					<span class="text-sm">{m.water_field_normally_open()}</span>
				</label>
				<label class="label">
					<span class="text-sm">{m.water_field_diameter()}</span>
					<input type="number" class="input" min="0" step="1" bind:value={diameter} />
				</label>
			{:else if kind === 'structure'}
				<label class="label">
					<span class="text-sm">{m.water_field_structure_type()}</span>
					<select class="select" bind:value={structureType} required>
						{#each lookups.structure_types as option (option.id)}
							<option value={String(option.id)}>{option.label}</option>
						{/each}
					</select>
				</label>
				<div class="grid grid-cols-2 gap-3">
					<label class="label">
						<span class="text-sm">{m.heat_field_capacity_kw()}</span>
						<input type="number" class="input" min="0" step="any" bind:value={capacity} />
					</label>
					<label class="label">
						<span class="text-sm">{m.heat_field_volume()}</span>
						<input type="number" class="input" min="0" step="any" bind:value={volume} />
					</label>
				</div>
			{:else if kind === 'substation'}
				<div class="label">
					<span class="text-sm">{m.nav_address()}</span>
					<p class="text-sm">{record.address_label ?? '–'}</p>
				</div>
				<label class="label">
					<span class="text-sm">{m.heat_field_station_type()}</span>
					<select class="select" bind:value={stationType}>
						{#each lookups.station_types as option (option.id)}
							<option value={String(option.id)}>{stationTypeLabel(String(option.id))}</option>
						{/each}
					</select>
				</label>
				<label class="label">
					<span class="text-sm">{m.heat_field_load_kw()}</span>
					<input type="number" class="input" min="0" step="any" bind:value={load} />
				</label>
				<label class="label">
					<span class="text-sm">{m.heat_field_meter()}</span>
					<input type="text" class="input" bind:value={meterNumber} />
				</label>
			{/if}

			<label class="label">
				<span class="text-sm">{m.form_status()}</span>
				<select class="select" bind:value={status}>
					<option value="">–</option>
					{#each statuses as option (option.value)}
						<option value={String(option.value)}>{option.label}</option>
					{/each}
				</select>
			</label>
			<label class="label">
				<span class="text-sm">{m.water_field_year()}</span>
				<input type="number" class="input" min="1850" max="2100" step="1" bind:value={year} />
			</label>
			<label class="label">
				<span class="text-sm">{m.water_field_comment()}</span>
				<textarea class="textarea" bind:value={comment}></textarea>
			</label>
		</fieldset>
	</form>
{/if}

{#if readonly}
	{#if editHref}
		<div class="sticky bottom-0 mt-6 mr-4 bg-surface-50-950 pb-2 pt-4">
			<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- editHref is built with resolve() by the caller -->
			<a href={editHref} class="btn preset-filled-primary-500 w-full"
				>{m.water_action_edit_in_planning()}</a
			>
		</div>
	{/if}
{:else}
	<div
		class="sticky bottom-0 mt-6 mr-4 flex flex-col items-end justify-end gap-3 bg-surface-50-950 pb-2 pt-4"
	>
		<button
			type="submit"
			form="heat-form"
			class="btn preset-filled-primary-500 w-full"
			disabled={saving}
		>
			{m.action_save()}
		</button>
		{#if oneditgeometry}
			<button type="button" class="btn preset-tonal w-full" onclick={oneditgeometry}>
				{m.water_action_edit_geometry()}
			</button>
		{/if}
		<button
			type="button"
			class="btn preset-filled-error-500 w-full"
			onclick={() => confirmBox?.open()}
		>
			{m.common_delete()}
		</button>
	</div>
{/if}

<MessageBox
	bind:this={confirmBox}
	heading={m.common_confirm()}
	message={m.message_heat_confirm_delete()}
	showAcceptButton={true}
	acceptText={m.common_delete()}
	onAccept={remove}
/>
