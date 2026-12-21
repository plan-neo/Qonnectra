<script lang="ts">
	import type { WaterKind, WaterRecord } from '$lib/remote/water/water-data';

	import { m } from '$lib/paraglide/messages';

	import AttributeList from '$lib/components/AttributeList.svelte';
	import MessageBox from '$lib/components/MessageBox.svelte';
	import AsbestosWarning from '$lib/components/water/AsbestosWarning.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { getStatusOptions } from '$lib/remote/conduit/attribute-options.remote';
	import { remoteErrorMessage } from '$lib/remote/shared/remote-error';
	import { pipeFunctionLabel, waterLabel } from '$lib/remote/water/water-data';
	import {
		deleteWaterFeature,
		getWaterFeature,
		getWaterLookups,
		updateWaterFeature
	} from '$lib/remote/water/water.remote';
	import { isAsbestos } from '$lib/water/asbestos';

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
		kind: WaterKind;
		uuid: string;
		/** Called with the feature's display name, for the drawer header. */
		ontitle?: (title: string) => void;
		/** Called after a save. */
		onsaved?: (record: WaterRecord) => void;
		/** Called after a delete. */
		ondeleted?: () => void;
		/** Shows a "move / reshape" button when given (planning only). */
		oneditgeometry?: () => void;
		/** Show the attributes without editing (map and outage pages). */
		readonly?: boolean;
		/** In read-only mode: link to edit the feature in the planning tab. */
		editHref?: string;
	} = $props();

	// svelte-ignore state_referenced_locally
	const [record, lookups, statuses] = await Promise.all([
		getWaterFeature({ kind, uuid }),
		getWaterLookups(),
		getStatusOptions()
	]);

	// svelte-ignore state_referenced_locally
	ontitle(waterLabel(kind, record));

	let name = $state(record.name ?? '');
	let status = $state(record.status != null ? String(record.status) : '');
	let year = $state(record.year != null ? String(record.year) : '');
	let comment = $state(record.comment ?? '');
	let diameter = $state(record.diameter_dn != null ? String(record.diameter_dn) : '');
	let pipeFunction = $state(record.function ?? 'distribution');
	let material = $state(record.material != null ? String(record.material) : '');
	let pressureZone = $state(record.pressure_zone ?? '');
	let fittingType = $state(record.fitting_type != null ? String(record.fitting_type) : '');
	let normallyOpen = $state(record.normally_open ?? true);
	let structureType = $state(record.structure_type != null ? String(record.structure_type) : '');
	let meterNumber = $state(record.meter_number ?? '');
	let meterLocation = $state(record.meter_location ?? '');

	/** Label of an option id in a lookup list. */
	function optionLabel(list: { id: number | string; label: string }[], id: unknown): string | null {
		return list.find((option) => String(option.id) === String(id))?.label ?? null;
	}

	/** The attributes as label/value rows for the read view. */
	function readRows(): { label: string; value: string | number | null | undefined }[] {
		const rows: { label: string; value: string | number | null | undefined }[] = [
			{ label: m.common_name(), value: record.name }
		];
		const dn = record.diameter_dn != null ? `DN ${record.diameter_dn}` : null;
		switch (kind) {
			case 'pipe':
				rows.push(
					{ label: m.water_field_function(), value: pipeFunctionLabel(record.function) },
					{ label: m.water_field_material(), value: record.material_name },
					{ label: m.water_field_diameter(), value: dn },
					{ label: m.water_field_pressure_zone(), value: record.pressure_zone },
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
				rows.push({ label: m.water_field_structure_type(), value: record.structure_type_name });
				break;
			case 'connection':
				rows.push(
					{ label: m.nav_address(), value: record.address_label },
					{ label: m.water_field_meter_number(), value: record.meter_number },
					{ label: m.water_field_meter_location(), value: record.meter_location },
					{ label: m.water_field_diameter(), value: dn }
				);
				break;
		}
		rows.push(
			{
				label: m.form_status(),
				value: optionLabel(
					statuses.map((option) => ({ id: option.value, label: option.label })),
					record.status
				)
			},
			{ label: m.water_field_year(), value: record.year },
			{ label: m.water_field_comment(), value: record.comment }
		);
		return rows;
	}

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
					function: pipeFunction,
					material: num(material),
					diameter_dn: num(diameter),
					pressure_zone: pressureZone.trim() || null
				};
			case 'fitting':
				return {
					...common,
					fitting_type: Number(fittingType),
					diameter_dn: num(diameter),
					normally_open: normallyOpen
				};
			case 'structure':
				return { ...common, structure_type: Number(structureType) };
			case 'connection':
				return {
					...common,
					diameter_dn: num(diameter),
					meter_number: meterNumber.trim() || null,
					meter_location: meterLocation.trim() || null
				};
		}
	}

	/** Saves the attributes. */
	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		try {
			const updated = await updateWaterFeature({ kind, uuid, fields: fields() });
			ontitle(waterLabel(kind, updated));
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
			await deleteWaterFeature({ kind, uuid });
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

{#if kind === 'pipe' && isAsbestos(record.material_name)}
	<AsbestosWarning />
{/if}
{#if readonly}
	<AttributeList rows={readRows()} />
{:else}
	<form id="water-form" class="mr-4" onsubmit={save}>
		<fieldset class="flex flex-col gap-4">
			<label class="label">
				<span class="text-sm">{m.common_name()}</span>
				<input type="text" class="input" bind:value={name} />
			</label>

			{#if kind === 'pipe'}
				<label class="label">
					<span class="text-sm">{m.water_field_function()}</span>
					<select class="select" bind:value={pipeFunction}>
						{#each lookups.functions as option (option.id)}
							<option value={option.id}>{pipeFunctionLabel(String(option.id))}</option>
						{/each}
					</select>
				</label>
				<label class="label">
					<span class="text-sm">{m.water_field_material()}</span>
					<select class="select" bind:value={material}>
						<option value="">–</option>
						{#each lookups.materials as option (option.id)}
							<option value={String(option.id)}>{option.label}</option>
						{/each}
					</select>
				</label>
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
			{:else if kind === 'structure'}
				<label class="label">
					<span class="text-sm">{m.water_field_structure_type()}</span>
					<select class="select" bind:value={structureType} required>
						{#each lookups.structure_types as option (option.id)}
							<option value={String(option.id)}>{option.label}</option>
						{/each}
					</select>
				</label>
			{:else if kind === 'connection'}
				<div class="label">
					<span class="text-sm">{m.nav_address()}</span>
					<p class="text-sm opacity-80">{record.address_label ?? '–'}</p>
				</div>
				<label class="label">
					<span class="text-sm">{m.water_field_meter_number()}</span>
					<input type="text" class="input" bind:value={meterNumber} />
				</label>
				<label class="label">
					<span class="text-sm">{m.water_field_meter_location()}</span>
					<input type="text" class="input" bind:value={meterLocation} />
				</label>
			{/if}

			{#if kind !== 'structure'}
				<label class="label">
					<span class="text-sm">{m.water_field_diameter()}</span>
					<input type="number" class="input" min="0" step="1" bind:value={diameter} />
				</label>
			{/if}
			{#if kind === 'pipe'}
				<label class="label">
					<span class="text-sm">{m.water_field_pressure_zone()}</span>
					<input type="text" class="input" bind:value={pressureZone} />
				</label>
				<div class="label">
					<span class="text-sm">{m.water_field_length()}</span>
					<p class="text-sm opacity-80">{(record.length ?? 0).toFixed(1)} m</p>
				</div>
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
			form="water-form"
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
	message={m.message_water_confirm_delete()}
	showAcceptButton={true}
	acceptText={m.common_delete()}
	onAccept={remove}
/>
