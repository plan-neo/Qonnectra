<script lang="ts">
	import AnalysisPage from '$lib/components/analysis/AnalysisPage.svelte';
	import { HEAT_ANALYSES, t } from '$lib/analysis/analysis-config';
</script>

<AnalysisPage
	utility="heat"
	analyses={HEAT_ANALYSES}
	title={t({ de: 'Wärme-Analysen', en: 'Heat analyses' })}
/>
