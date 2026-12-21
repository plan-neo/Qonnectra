<script lang="ts">
	import type { SewerKind, SewerRecord } from '$lib/remote/sewer/sewer-data';

	import { m } from '$lib/paraglide/messages';

	import AttributeList from '$lib/components/AttributeList.svelte';
	import MessageBox from '$lib/components/MessageBox.svelte';
	import { globalToaster } from '$lib/stores/toaster';
	import { getStatusOptions } from '$lib/remote/conduit/attribute-options.remote';
	import {
		conditionLabel,
		damageLabel,
		pipeTypeLabel,
		sewerLabel,
		systemLabel
	} from '$lib/remote/sewer/sewer-data';
	import {
		deleteSewerFeature,
		getSewerFeature,
		getSewerLookups,
		updateSewerFeature
	} from '$lib/remote/sewer/sewer.remote';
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
		kind: SewerKind;
		uuid: string;
		/** Called with the feature's display name, for the drawer header. */
		ontitle?: (title: string) => void;
		/** Called after a save. */
		onsaved?: (record: SewerRecord) => void;
		/** Called after a delete. */
		ondeleted?: () => void;
		/** Shows a "move / reshape" button when given (planning only). */
		oneditgeometry?: () => void;
		/** Show the attributes without editing (map and flow pages). */
		readonly?: boolean;
		/** In read-only mode: link to edit the feature in the planning tab. */
		editHref?: string;
	} = $props();

	// svelte-ignore state_referenced_locally
	const [record, lookups, statuses] = await Promise.all([
		getSewerFeature({ kind, uuid }),
		getSewerLookups(),
		getStatusOptions()
	]);

	// svelte-ignore state_referenced_locally
	ontitle(sewerLabel(kind, record));

	const str = (value: unknown) => (value === null || value === undefined ? '' : String(value));

	let name = $state(record.name ?? '');
	let status = $state(str(record.status));
	let year = $state(str(record.year));
	let comment = $state(record.comment ?? '');
	let system = $state(record.system ?? 'combined');
	let pipeType = $state(record.pipe_type ?? 'gravity');
	let material = $state(str(record.material));
	let diameter = $state(str(record.diameter_dn));
	let invertStart = $state(str(record.invert_start));
	let invertEnd = $state(str(record.invert_end));
	let condition = $state(str(record.condition_class));
	let inspection = $state(record.inspection_date ?? '');
	let coverLevel = $state(str(record.cover_level));
	let invertLevel = $state(str(record.invert_level));
	let inspectionChamber = $state(record.inspection_chamber ?? false);
	let structureType = $state(str(record.structure_type));
	let volume = $state(str(record.volume_m3));
	let code = $state(record.code ?? 'BAB');

	let confirmBox = $state<ReturnType<typeof MessageBox> | null>(null);
	let saving = $state(false);

	/** Empty input as null, else the number. */
	function num(value: string): number | null {
		return value.trim() === '' ? null : Number(value);
	}

	/** Metres with two decimals, or null. */
	function metres(value: number | null | undefined): string | null {
		return value === null || value === undefined ? null : `${value.toFixed(2)} m`;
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
					system,
					pipe_type: pipeType,
					material: num(material),
					diameter_dn: num(diameter),
					invert_start: num(invertStart),
					invert_end: num(invertEnd),
					condition_class: num(condition),
					inspection_date: inspection || null
				};
			case 'manhole':
				return {
					...common,
					system,
					material: num(material),
					diameter_dn: num(diameter),
					cover_level: num(coverLevel),
					invert_level: num(invertLevel)
				};
			case 'connection':
				return {
					...common,
					system,
					material: num(material),
					diameter_dn: num(diameter),
					inspection_chamber: inspectionChamber
				};
			case 'structure':
				return { ...common, structure_type: Number(structureType), volume_m3: num(volume) };
			case 'damage':
				return {
					...common,
					code,
					condition_class: num(condition),
					inspection_date: inspection || null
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
					{ label: m.sewer_field_system(), value: systemLabel(record.system) },
					{ label: m.sewer_field_pipe_type(), value: pipeTypeLabel(record.pipe_type) },
					{ label: m.sewer_field_material(), value: record.material_name },
					{ label: m.sewer_field_diameter(), value: dn },
					{ label: m.sewer_field_manhole_upstream(), value: record.manhole_upstream_name },
					{ label: m.sewer_field_manhole_downstream(), value: record.manhole_downstream_name },
					{ label: m.sewer_field_invert_start(), value: metres(record.invert_start) },
					{ label: m.sewer_field_invert_end(), value: metres(record.invert_end) },
					{
						label: m.sewer_field_slope(),
						value: record.slope != null ? `${record.slope.toFixed(1)} ‰` : null
					},
					{ label: m.sewer_field_length(), value: `${(record.length ?? 0).toFixed(1)} m` },
					{ label: m.sewer_field_condition(), value: conditionLabel(record.condition_class) },
					{ label: m.sewer_field_inspection(), value: record.inspection_date }
				);
				break;
			case 'manhole':
				rows.push(
					{ label: m.sewer_field_system(), value: systemLabel(record.system) },
					{ label: m.sewer_field_material(), value: record.material_name },
					{ label: m.sewer_field_diameter(), value: dn },
					{ label: m.sewer_field_cover_level(), value: metres(record.cover_level) },
					{ label: m.sewer_field_invert_level(), value: metres(record.invert_level) },
					{ label: m.sewer_field_depth(), value: metres(record.depth) }
				);
				break;
			case 'connection':
				rows.push(
					{ label: m.nav_address(), value: record.address_label },
					{ label: m.sewer_field_system(), value: systemLabel(record.system) },
					{ label: m.sewer_field_material(), value: record.material_name },
					{ label: m.sewer_field_diameter(), value: dn },
					{
						label: m.sewer_field_inspection_chamber(),
						value: record.inspection_chamber ? m.common_yes() : m.common_no()
					},
					{ label: m.sewer_field_length(), value: `${(record.length ?? 0).toFixed(1)} m` }
				);
				break;
			case 'structure':
				rows.push(
					{ label: m.sewer_field_structure_type(), value: record.structure_type_name },
					{
						label: m.sewer_field_volume(),
						value: record.volume_m3 != null ? `${record.volume_m3} m³` : null
					}
				);
				break;
			case 'damage':
				rows.push(
					{ label: m.sewer_field_damage_code(), value: damageLabel(record.code) },
					{ label: m.sewer_field_condition(), value: conditionLabel(record.condition_class) },
					{ label: m.sewer_kind_pipe(), value: record.pipe_name },
					{
						label: m.sewer_field_position(),
						value: record.position != null ? `${record.position.toFixed(1)} m` : null
					},
					{ label: m.sewer_field_inspection(), value: record.inspection_date }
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
			{ label: m.sewer_field_year(), value: record.year },
			{ label: m.sewer_field_comment(), value: record.comment }
		);
		return rows;
	}

	/** Saves the attributes. */
	async function save(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		try {
			const updated = await updateSewerFeature({ kind, uuid, fields: fields() });
			ontitle(sewerLabel(kind, updated));
			onsaved(updated);
			globalToaster.success({ title: m.title_success(), description: m.message_sewer_saved() });
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_sewer_save_failed()
			});
		} finally {
			saving = false;
		}
	}

	/** Deletes the feature after confirmation. */
	async function remove() {
		try {
			await deleteSewerFeature({ kind, uuid });
			globalToaster.success({ title: m.title_success(), description: m.message_sewer_deleted() });
			ondeleted();
		} catch (err) {
			globalToaster.error({
				title: m.common_error(),
				description: remoteErrorMessage(err) ?? m.message_sewer_delete_failed()
			});
		}
	}

	const conditionOptions = [0, 1, 2, 3, 4, 5];
</script>

{#if readonly}
	<AttributeList rows={readRows()} />
{:else}
	<form id="sewer-form" class="mr-4" onsubmit={save}>
		<fieldset class="flex flex-col gap-4">
			<label class="label">
				<span class="text-sm">{m.common_name()}</span>
				<input type="text" class="input" bind:value={name} />
			</label>

			{#if kind === 'structure'}
				<label class="label">
					<span class="text-sm">{m.sewer_field_structure_type()}</span>
					<select class="select" bind:value={structureType} required>
						{#each lookups.structure_types as option (option.id)}
							<option value={String(option.id)}>{option.label}</option>
						{/each}
					</select>
				</label>
				<label class="label">
					<span class="text-sm">{m.sewer_field_volume()}</span>
					<input type="number" class="input" min="0" step="any" bind:value={volume} />
				</label>
			{:else if kind === 'damage'}
				<label class="label">
					<span class="text-sm">{m.sewer_field_damage_code()}</span>
					<select class="select" bind:value={code} required>
						{#each lookups.damage_codes as option (option.id)}
							<option value={String(option.id)}>{damageLabel(String(option.id))}</option>
						{/each}
					</select>
				</label>
				<div class="label">
					<span class="text-sm">{m.sewer_kind_pipe()}</span>
					<p class="text-sm">
						{record.pipe_name ?? '–'}{record.position != null
							? ` · ${record.position.toFixed(1)} m`
							: ''}
					</p>
				</div>
			{:else}
				<label class="label">
					<span class="text-sm">{m.sewer_field_system()}</span>
					<select class="select" bind:value={system}>
						{#each lookups.systems as option (option.id)}
							<option value={String(option.id)}>{systemLabel(String(option.id))}</option>
						{/each}
					</select>
				</label>
				{#if kind === 'pipe'}
					<label class="label">
						<span class="text-sm">{m.sewer_field_pipe_type()}</span>
						<select class="select" bind:value={pipeType}>
							{#each lookups.pipe_types as option (option.id)}
								<option value={String(option.id)}>{pipeTypeLabel(String(option.id))}</option>
							{/each}
						</select>
					</label>
				{/if}
				{#if kind === 'connection'}
					<div class="label">
						<span class="text-sm">{m.nav_address()}</span>
						<p class="text-sm">{record.address_label ?? '–'}</p>
					</div>
				{/if}
				<label class="label">
					<span class="text-sm">{m.sewer_field_material()}</span>
					<select class="select" bind:value={material}>
						<option value="">–</option>
						{#each lookups.materials as option (option.id)}
							<option value={String(option.id)}>{option.label}</option>
						{/each}
					</select>
				</label>
				<label class="label">
					<span class="text-sm">{m.sewer_field_diameter()}</span>
					<input type="number" class="input" min="0" step="1" bind:value={diameter} />
				</label>
			{/if}

			{#if kind === 'pipe'}
				<div class="grid grid-cols-2 gap-3">
					<label class="label">
						<span class="text-sm">{m.sewer_field_invert_start()}</span>
						<input type="number" class="input" step="0.01" bind:value={invertStart} />
					</label>
					<label class="label">
						<span class="text-sm">{m.sewer_field_invert_end()}</span>
						<input type="number" class="input" step="0.01" bind:value={invertEnd} />
					</label>
				</div>
				<div class="label">
					<span class="text-sm">{m.sewer_field_slope()} · {m.sewer_field_length()}</span>
					<p class="text-sm">
						{record.slope != null ? `${record.slope.toFixed(1)} ‰` : '–'} · {(
							record.length ?? 0
						).toFixed(1)} m
					</p>
				</div>
			{:else if kind === 'manhole'}
				<div class="grid grid-cols-2 gap-3">
					<label class="label">
						<span class="text-sm">{m.sewer_field_cover_level()}</span>
						<input type="number" class="input" step="0.01" bind:value={coverLevel} />
					</label>
					<label class="label">
						<span class="text-sm">{m.sewer_field_invert_level()}</span>
						<input type="number" class="input" step="0.01" bind:value={invertLevel} />
					</label>
				</div>
			{:else if kind === 'connection'}
				<label class="flex items-center gap-2">
					<input type="checkbox" class="checkbox" bind:checked={inspectionChamber} />
					<span class="text-sm">{m.sewer_field_inspection_chamber()}</span>
				</label>
			{/if}

			{#if kind === 'pipe' || kind === 'damage'}
				<label class="label">
					<span class="text-sm">{m.sewer_field_condition()}</span>
					<select class="select" bind:value={condition}>
						<option value="">–</option>
						{#each conditionOptions as value (value)}
							<option value={String(value)}>{conditionLabel(value)}</option>
						{/each}
					</select>
				</label>
				<label class="label">
					<span class="text-sm">{m.sewer_field_inspection()}</span>
					<input type="date" class="input" bind:value={inspection} />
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
				<span class="text-sm">{m.sewer_field_year()}</span>
				<input type="number" class="input" min="1850" max="2100" step="1" bind:value={year} />
			</label>
			<label class="label">
				<span class="text-sm">{m.sewer_field_comment()}</span>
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
				>{m.sewer_action_edit_in_planning()}</a
			>
		</div>
	{/if}
{:else}
	<div
		class="sticky bottom-0 mt-6 mr-4 flex flex-col items-end justify-end gap-3 bg-surface-50-950 pb-2 pt-4"
	>
		<button
			type="submit"
			form="sewer-form"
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
	message={m.message_sewer_confirm_delete()}
	showAcceptButton={true}
	acceptText={m.common_delete()}
	onAccept={remove}
/>
