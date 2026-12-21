<script lang="ts">
	import AnalysisPage from '$lib/components/analysis/AnalysisPage.svelte';
	import { SEWER_ANALYSES, t } from '$lib/analysis/analysis-config';
</script>

<AnalysisPage
	utility="sewer"
	analyses={SEWER_ANALYSES}
	title={t({ de: 'Abwasser-Analysen', en: 'Sewer analyses' })}
/>
