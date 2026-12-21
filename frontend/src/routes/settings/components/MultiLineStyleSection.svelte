<script lang="ts">
	import { m } from '$lib/paraglide/messages';

	import MultiLineSettingsPanel from '$lib/components/MultiLineSettingsPanel.svelte';

	import StyleSection from './StyleSection.svelte';
</script>

<StyleSection title={m.settings_multi_line_style()}>
	<p class="mt-2 text-sm text-surface-600-400">{m.settings_multi_line_hint()}</p>
	<div class="mt-4 max-w-xl">
		<MultiLineSettingsPanel />
	</div>
</StyleSection>
