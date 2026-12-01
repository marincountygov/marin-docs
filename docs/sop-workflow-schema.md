# SOP workflow data

The `marin:` properties in each SOP page's JSON-LD that `sop/flow-view.js` reads to draw the Flow view.

## The workflow

Each SOP has one `marin:workflow` of type `marin:Workflow`, with a `marin:workflowType` and a `description` of how it was derived from the source.

| `marin:workflowType` | Start and end | Drawn as |
|---|---|---|
| `branching-decision-tree`, `conditional-workflow` | One `marin:entryStep` and one `marin:completionStep` | A chart |
| `procedure-library` | `marin:entrySteps`, a list, and no completion step | Steps grouped by section |

## Each step

Every `HowToStep` ends in exactly one of these:

- `marin:nextStep`: one way forward.
- `marin:decision` (type `marin:Decision`): a `question` and `options`. Each option has a `label`, a `condition`, an optional `marin:outcome` and a `marin:nextStep`.
- `marin:terminalNode: true`: the end of a path.

Two options may point to the same step. Both are drawn. An option with no `marin:nextStep` means the source does not say what happens. It is drawn as not specified, and it is not marked as an end.

`marin:decision` changes where the reader goes. `marin:conditionalNotes` is a note about a choice inside one step and draws no line.

`marin:nodeType` is a cross-check only. A step is a decision when it has a `marin:decision`.

## Keeping it in step with the page

A heading, step name or section title that changes in the HTML must change in the JSON-LD `name` too, or the Flow view and the JSON download differ from the text.
