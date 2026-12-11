"""CLI group for the task tracker interface entry point."""
import click


@click.group()
def cli():
    """Task tracker."""
    pass


if __name__ == '__main__':
    cli()
